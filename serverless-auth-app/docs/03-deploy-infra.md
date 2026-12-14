# 03 インフラを構築しよう (CDK)

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 Cognito でログイン →](04-cognito-login.md)

## この章のゴール

- CDK のコード（`infra/lib/` の 2 つのファイル）の ①〜⑩ が、それぞれ何を作るのかを説明できる
- 自分専用の Cognito のドメイン名を決めて、`cdk deploy --all` でデプロイできる
- デプロイの出力（サイトの URL など）を確認し、画面が開くことを確かめられる

---

## 1. 作るリソースの全体

![全体構成図](../images/architecture.svg)

この教材の CDK アプリには、**スタックが 2 つ** あります。

| スタック | リージョン | ファイル | 中身 |
|---|---|---|---|
| `ServerlessAuthWafStack` | **us-east-1** | `infra/lib/waf-stack.ts` | WAF のウェブ ACL（⑨） |
| `ServerlessAuthAppStack` | **東京** | `infra/lib/serverless-auth-app-stack.ts` | それ以外のすべて（①〜⑧・⑩） |

コードには、コメントで **①〜⑩** の番号を付けてあります。この章では、番号の順にコードを読んでいきます。エディタでファイルを開き、横に並べて読んでください。

| 番号 | 作るもの | 使う章 |
|---|---|---|
| ① | DynamoDB のテーブル（1 つだけ。GSI1 付き） | 06 |
| ② | Cognito のユーザープールと、確認後トリガーの Lambda | 04 |
| ③ | ユーザープールのグループ `moderators` | 07 |
| ④ | API の本体の Lambda | 05・06 |
| ⑤ | 画面用の S3 バケット・HTTP API（の入れ物）・CloudFront | 04・07 |
| ⑥ | マネージドログインのドメインとアプリクライアント | 04 |
| ⑦ | JWT オーソライザーと API のルート | 05 |
| ⑧ | 画面のファイルと `config.json` のアップロード | 04 |
| ⑨ | WAF のウェブ ACL（us-east-1） | 07 |
| ⑩ | 出力（次の章で使う値） | 04〜 |

## 2. 設定値（cdk.json）と、自分のドメイン名を決める

変えることのある値は、`infra/cdk.json` の `context` にまとめてあります。

| キー | 値 | 意味 |
|---|---|---|
| `region` | `ap-northeast-1` | 本体のスタックのリージョン（WAF は常に us-east-1） |
| `cognitoDomainPrefix` | `board-app-change-me-1234` | **マネージドログインの URL の先頭部分（必ず変える）** |
| `mfa` | `OPTIONAL` | MFA の設定（`OFF` / `OPTIONAL` / `REQUIRED`）。07 章で変える |
| `enableWaf` | `true` | `false` にすると WAF を作らない（費用を避けたいとき） |
| `rateLimitPerMinute` | `100` | WAF のレート制限：1 つの IP から `/api/` への 1 分あたりの上限 |
| `apiThrottleRate` / `apiThrottleBurst` | `20` / `40` | API Gateway のステージ全体のスロットリング |

### 自分専用のドメイン名にする

マネージドログインの画面は、次の URL で表示されます。

```text
https://<cognitoDomainPrefix>.auth.ap-northeast-1.amazoncognito.com
```

この先頭部分は、**東京リージョンの中で世界に 1 つ** でなければなりません。ほかの人と同じ名前だとデプロイが失敗するので、`cdk.json` の `cognitoDomainPrefix` を、自分だけの名前に変えてください。

```json
"cognitoDomainPrefix": "board-app-<自分の名前や学籍番号など>",
```

> [!IMPORTANT]
> 使える文字は **英小文字・数字・ハイフン** です。`aws`・`amazon`・`cognito` という文字を含む名前は使えません。ほかの人に推測されても困る情報（パスワードなど）は入れないでください。

## 3. コードを読む

### ① DynamoDB のテーブル

`dynamodb.TableV2` で、**テーブルを 1 つだけ** 作ります。ボード・メンバー・投稿・コメント・タスク・プロフィールを、すべてこの 1 つに入れます（**シングルテーブル設計**、06 章）。

- パーティションキー `PK`・ソートキー `SK` という、**意味を持たない名前** にしています。いろいろな種類の項目を入れるためです。
- **GSI1**（グローバルセカンダリインデックス）を 1 つだけ作ります。キーは `GSI1PK`・`GSI1SK` です。
- `billing: Billing.onDemand()`：使った分だけの料金（オンデマンド）です。

> [!NOTE]
> `TableV2` は、CloudFormation では `AWS::DynamoDB::GlobalTable` というリソースになります。名前に「Global」と付いていますが、レプリカ（ほかのリージョンへのコピー）を指定していないので、東京の普通のテーブルとして動きます。CDK では、新しく作るテーブルには `TableV2` が勧められています。

### ② Cognito のユーザープール

| 設定 | 値 | 意味 |
|---|---|---|
| `featurePlan` | `ESSENTIALS` | 機能プラン。マネージドログインとリフレッシュトークンのローテーションに必要 |
| `selfSignUpEnabled` | `true` | だれでもサインアップできる |
| `signInAliases` | `{ email: true }` | **メールアドレス** でサインインする |
| `autoVerify` | `{ email: true }` | サインアップのとき、確認コードをメールで送る |
| `passwordPolicy` | 12 文字以上・大文字・小文字・数字 | パスワードの決まり |
| `mfa` / `mfaSecondFactor` | `OPTIONAL` / TOTP だけ | MFA は任意。認証アプリ（TOTP）だけを使い、SMS は使わない |
| `accountRecovery` | `EMAIL_ONLY` | パスワードを忘れたら、メールで再設定する |
| `email` | `UserPoolEmail.withCognito()` | Cognito の既定のメール送信（1 日の送信数に上限あり） |
| `lambdaTriggers` | `postConfirmation` | 確認が終わったら Lambda を呼ぶ |

`selfSignUpEnabled: true` で **だれでもサインアップできる** ことに注意してください。サインアップできることと、ボードの中を見られることは別です。それを決めるのが ④ の Lambda（認可）です。

**確認後トリガー**（`lambda/triggers/post_confirmation.py`）は、メールの確認コードを入力し終えたときに 1 回だけ呼ばれ、ユーザーの `sub`（変わらない ID）とメールアドレスを DynamoDB に **プロフィール** として書きます。ボードへの招待で、メールアドレスから人を探すのに使います。

> [!WARNING]
> `removalPolicy: RemovalPolicy.DESTROY` で、`cdk destroy` のときに **ユーザープールを登録したユーザーごと削除** します。学習用の設定です。本番では、間違って消さないように `RETAIN` にし、`deletionProtection` も有効にします。

### ③ ユーザープールのグループ

`moderators` という **グループ** を作ります。グループに入れたユーザーのトークンには、`cognito:groups` というクレームにグループ名が入ります。サイト全体の運営者を表すのに使います（07 章でユーザーを追加します）。

### ④ API の本体の Lambda

`lambda/api/` のコードを、1 つの Lambda 関数（`serverless-auth-app-api`）にします。すべての API をこの 1 つの関数で受け、`app.py` の中で振り分けます。

- `table.grantReadWriteData(apiFn)`：**このテーブル（とその GSI）だけ** を読み書きできる権限です。
- ロググループは、保存期間 1 週間で明示的に作っています（`logGroupFor`）。`cdk destroy` でログも消えます。

### ⑤ S3 バケット・HTTP API の入れ物・CloudFront

- **S3 バケット**：画面のファイルを置きます。`BLOCK_ALL` で **直接は公開しません**。
- **HTTP API**：ここでは「入れ物」だけを作り、ルートは ⑦ で足します。ステージ（`$default`）に **スロットリング**（1 秒あたりの回数の上限）を付けています。
- **レスポンスヘッダーのポリシー**：画面に **CSP（Content-Security-Policy）** などのセキュリティのヘッダーを付けます。読み込めるスクリプトを自分のサイトのものだけにし、通信先を自分のサイトと Cognito のドメインだけにします（04 章）。
- **CloudFront**：1 つのドメインで、2 つの行き先に振り分けます。

| パス | 行き先 | キャッシュ | 説明 |
|---|---|---|---|
| `/*`（既定） | S3 | する | `S3BucketOrigin.withOriginAccessControl` で、**CloudFront からだけ** 読めるようにする（OAC） |
| `/api/*` | API Gateway | **しない** | `ALL_VIEWER_EXCEPT_HOST_HEADER` で、`Authorization` ヘッダーも API に転送する |

`webAclId` に ⑨ の WAF を指定して、CloudFront に WAF を付けます。

> [!NOTE]
> 画面と API が **同じドメイン**（`https://xxxx.cloudfront.net`）になるので、ブラウザの **CORS** の設定が要りません。別のドメインにすると、API Gateway に CORS の設定が必要になり、設定のミスもしやすくなります。

### ⑥ マネージドログインのドメインとアプリクライアント

- `userPool.addDomain`：`cognitoDomainPrefix` で、ログイン画面のドメインを作ります。`managedLoginVersion: NEWER_MANAGED_LOGIN` で、新しい **マネージドログイン** にします。
- `userPool.addClient`：画面（ブラウザ）用の **アプリクライアント** です。

| 設定 | 値 | 意味 |
|---|---|---|
| `generateSecret` | `false` | **シークレットを作らない**。ブラウザの JS は秘密を隠せないので、公開クライアントにする |
| `oAuth.flows` | `authorizationCodeGrant` | **認可コードフロー** だけを許可する（古い implicit は使わない） |
| `oAuth.scopes` | `openid`・`email`・`profile` | トークンに入れる情報の範囲 |
| `callbackUrls` / `logoutUrls` | CloudFront の URL | ログイン・ログアウトのあとに戻ってよい URL（これ以外には戻さない） |
| `accessTokenValidity` / `idTokenValidity` | 30 分 | 短くしておくと、盗まれたときの被害が小さい |
| `refreshTokenValidity` | 1 日 | 学習用に短め |
| `refreshTokenRotationGracePeriod` | 10 秒 | **リフレッシュトークンのローテーション** を有効にする |
| `enableTokenRevocation` | `true` | ログアウトでトークンを無効にできる |

- `CfnManagedLoginBranding`：マネージドログインの **見た目（スタイル）** です。`useCognitoProvidedValues: true` で Cognito の既定のスタイルを使います。CloudFormation で作るときは、これがないとログイン画面が表示されません。

コールバック URL に CloudFront の URL が必要なので、⑤ のあとにアプリクライアントを作っています。

### ⑦ JWT オーソライザーと API のルート

`HttpUserPoolAuthorizer` は、API Gateway の **JWT オーソライザー** を Cognito 用に設定してくれるクラスです。発行者（`iss`）にユーザープール、対象（`aud`）に ⑥ のアプリクライアントの ID を設定します。

`routes` の 17 本のルートすべてに `authorizer` を付けています。**認証なし** は、動作確認用の `GET /api/health` だけです。

> [!WARNING]
> ルートを足すときに `authorizer` を付け忘れると、そのルートは **だれでも呼べる** ようになります。この教材の Lambda は、トークンのクレームがないと 401 を返すように作ってあります（`auth.py`）が、オーソライザーを付けることを忘れないでください。くわしくは 05 章で説明します。

### ⑧ 画面のファイルと config.json

`BucketDeployment` で、`web/` フォルダのファイルを S3 にアップロードします。同時に、`Source.jsonData` で **`config.json`** を作って一緒に置きます。

```json
{
  "region": "ap-northeast-1",
  "userPoolId": "ap-northeast-1_xxxxxxxxx",
  "clientId": "xxxxxxxxxxxxxxxxxxxxxxxxxx",
  "cognitoDomain": "https://<cognitoDomainPrefix>.auth.ap-northeast-1.amazoncognito.com",
  "redirectUri": "https://xxxxxxxxxxxxxx.cloudfront.net/",
  "apiBase": "/api"
}
```

画面の JS は起動するときにこのファイルを読むので、**ユーザープール ID などを手で貼り付ける作業がいりません**。アップロードのたびに CloudFront のキャッシュも消します（`distributionPaths: ['/*']`）。

> [!NOTE]
> `config.json` に入っているのは **秘密ではない値** だけです。クライアント ID は、ログイン画面の URL にも出てくる公開の値です。シークレットのないアプリクライアントにしているので、ブラウザに置いても問題ありません。

### ⑨ WAF のウェブ ACL（us-east-1）

`waf-stack.ts` で、CloudFront 用のウェブ ACL（`scope: 'CLOUDFRONT'`）を作ります。ルールは 3 つです（くわしくは 07 章）。

| 優先順位 | ルール | 何をするか |
|---|---|---|
| 0 | `api-rate-limit` | 1 つの IP から `/api/` への 1 分間のリクエストが上限を超えたら、**429** を返してブロック |
| 1 | `AWSManagedRulesCommonRuleSet` | よくある攻撃（XSS・パスの悪用・大きすぎる本文など）を止める |
| 2 | `AWSManagedRulesKnownBadInputsRuleSet` | 既知の悪い入力のパターンを止める |

`bin/app.ts` で、2 つのスタックに `crossRegionReferences: true` を付けています。これで、us-east-1 のウェブ ACL の ARN を、東京のスタックから参照できます（CDK が SSM パラメータとカスタムリソースを使って受け渡します）。

### ⑩ 出力

デプロイが終わると、次の章で使う値が表示されます。`tools/` のスクリプトは、これらを CloudFormation から自動で読み込みます（`stack_outputs.py`）。

## 4. デプロイする

`infra` フォルダで、まずテンプレートを作れるか確認します。

```bash
cd infra
npx cdk synth -q
```

エラーが出なければ、**2 つのスタックをまとめて** デプロイします。

```bash
npx cdk deploy --all
```

IAM やセキュリティの変更の確認が表示されたら、内容を見て `y` を入力します（スタックごとに聞かれます）。

> [!NOTE]
> デプロイには **10〜20 分ほど** かかります。先に us-east-1 の WAF のスタック、次に東京の本体のスタックの順に作られます。いちばん時間がかかるのは CloudFront のディストリビューションの作成です。待っている間に、04 章の「1. OAuth 2.0 と OpenID Connect」を読んでおきましょう。

成功すると、次のような出力が表示されます（値は人によって違います）。

```text
Outputs:
ServerlessAuthAppStack.ApiDirectUrl = https://xxxxxxxxxx.execute-api.ap-northeast-1.amazonaws.com/
ServerlessAuthAppStack.CognitoDomain = https://board-app-xxxx.auth.ap-northeast-1.amazoncognito.com
ServerlessAuthAppStack.SiteUrl = https://dxxxxxxxxxxxxx.cloudfront.net/
ServerlessAuthAppStack.TableName = serverless-auth-app-main
ServerlessAuthAppStack.UserPoolClientId = xxxxxxxxxxxxxxxxxxxxxxxxxx
ServerlessAuthAppStack.UserPoolId = ap-northeast-1_xxxxxxxxx
...
```

`tools` フォルダからも確認できます（venv を有効にしてから）。

```bash
cd ../tools
python stack_outputs.py
```

> [!TIP]
> デプロイが `... already exists` のようなエラーで止まった場合は、`cognitoDomainPrefix` がほかの人と同じになっている可能性があります。名前を変えて、もう一度 `npx cdk deploy --all` を実行してください（09 章のトラブルシューティングも参照）。

## 5. 画面を開いてみる

`SiteUrl` をブラウザで開きます。「チームボード」の画面と **ログイン / サインアップ** のボタンが表示されれば成功です（ログインは 04 章で行います）。

> [!NOTE]
> CloudFront のディストリビューションができてすぐは、まれに画面が表示されないことがあります。数分待ってから再読み込みしてください。

## 6. コンソールで確認する

AWS マネジメントコンソールで、リージョンが **東京** になっていることを確認してから、次を見てみましょう。

- **Amazon Cognito** → **ユーザープール** → `serverless-auth-app-users`
  - **アプリケーション** → **アプリクライアント** → `serverless-auth-app-web`：**ログインページ** のタブで、コールバック URL・OAuth のフロー・スコープを確認
  - **ブランディング** → **ドメイン**：`<cognitoDomainPrefix>.auth.ap-northeast-1.amazoncognito.com`（マネージドログイン）
  - **グループ**：`moderators`
- **API Gateway** → `serverless-auth-app-api` → **認可**：ルートごとに `serverless-auth-app-jwt` が付いている
- **DynamoDB** → **テーブル**：`serverless-auth-app-main`（**インデックス** タブに `GSI1`）
- **CloudFront** → **ディストリビューション**：**ビヘイビア** タブに `/api/*` と `Default (*)`、**セキュリティ** の欄に WAF が関連付けられている
- リージョンを **us-east-1（バージニア北部）** に切り替えて **CloudFormation** → `ServerlessAuthWafStack` がある

> [!TIP]
> コンソールのメニュー名や画面は、時期によって変わることがあります。見つからないときは、上の検索欄でサービス名を検索してください。

---

## ✅ チェックリスト

- [ ] ①〜⑩ のそれぞれが何を作るかを説明できる
- [ ] `cognitoDomainPrefix` を自分専用の名前に変えた
- [ ] `npx cdk deploy --all` が成功し、出力が表示された
- [ ] `SiteUrl` を開くと、ログインのボタンが表示された
- [ ] コンソールで、ユーザープール・JWT オーソライザー・テーブル・CloudFront の WAF を確認できた

## 💡 考えてみよう

- アプリクライアントにシークレットを作らない（`generateSecret: false`）のは、なぜでしょうか？ シークレットを作って `config.json` に入れると、どうなるでしょうか？
- コールバック URL を登録しておかないと（だれのサイトにでも戻せると）、どんな攻撃ができてしまうでしょうか？

<details>
<summary>解答例</summary>

- ブラウザで動く JS のコードと設定は、だれでも開発者ツールで見られるからです。シークレットを `config.json` に入れると、だれでも読めるので「秘密」になりません。そこで、ブラウザやスマートフォンのアプリは **シークレットのない公開クライアント** にして、代わりに **PKCE**（04 章）で「ログインを始めた本人だけがトークンを受け取れる」ようにします。
- 攻撃者が、自分のサイトを戻り先にしたログインの URL を作って人に開かせると、ログインしたあとの **認可コード（やトークン）が攻撃者のサイトに送られて** しまいます。Cognito は、登録されたコールバック URL と **完全に一致** する URL にしか戻さないので、これを防げます。

</details>

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 Cognito でログイン →](04-cognito-login.md)
