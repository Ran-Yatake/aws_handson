# 04 OIDC で AWS とつなぐ

[← 03 最初のワークフロー](03-first-workflow.md) ｜ [目次](../README.md) ｜ [次へ：05 検証・承認・本番 →](05-deploy-pipeline.md)

## この章のゴール

- OIDC で認証情報をもらう流れを、順番に説明できる
- 信頼ポリシーの `aud` と `sub` の意味が分かり、広すぎる書き方を見分けられる
- GitHub に渡す権限を、「CDK のロールを引き受けるだけ」にしぼれる
- 検証環境用と本番環境用の入口を、別々に作れる

---

この章で、AWS に土台を作ります。サイトはまだ作りません。料金がかかるものは、ほとんどありません。

## 1. 鍵の代わりに、証明書を見せる

![OIDC で認証情報をもらう流れ](../images/oidc-flow.svg)

**OIDC**（OpenID Connect）は、「この人は、たしかにだれだれです」と、ほかのサービスに伝えるための決まりです。GitHub Actions と AWS の間では、次のように使います。

1. ジョブが、GitHub に「証明書をください」と頼む
2. GitHub が、**トークン** を作って渡す。トークンには、リポジトリの名前・ブランチ・environment などが書かれていて、GitHub の **署名** が付いている
3. ジョブが、AWS の **STS**（一時的な認証情報を出すサービス）にトークンを見せて、「このロールを使いたい」と頼む（`AssumeRoleWithWebIdentity`）
4. STS が、署名が本物か、期限が切れていないか、そして **ロールの信頼ポリシーに合っているか** を確かめる
5. 合っていれば、**1 時間で切れる認証情報** が返ってくる

ここで出てきた言葉を整理します。

| 言葉 | 意味 |
|---|---|
| **IAM ロール** | 権限のまとまり。人やプログラムが、一時的に「引き受けて」使う |
| **信頼ポリシー** | ロールに付ける決まりのうち、「**だれが** 引き受けてよいか」を書いたもの |
| **許可ポリシー** | ロールに付ける決まりのうち、「引き受けた人が **何を** してよいか」を書いたもの |
| **OIDC プロバイダー** | AWS に登録する、「この発行者のトークンを受け付ける」という設定 |

GitHub にも AWS にも、長く使える鍵はどこにも残りません。

## 2. トークンに書いてあること

信頼ポリシーでは、おもに 2 つの項目を見ます。

| 項目 | 意味 | GitHub Actions から AWS へのとき |
|---|---|---|
| **`aud`**（audience、宛先） | だれに見せるためのトークンか | `sts.amazonaws.com` |
| **`sub`**（subject、主体） | だれの、何のためのトークンか | 下の図 |

![sub の読み方](../images/sub-claim.svg)

`sub` の前半は、リポジトリです。**2026 年 7 月 15 日より後に作ったリポジトリ** では、名前のうしろに `@番号` が付きます。

```text
repo:kujira-student@1001/kujira-gelato@2002:environment:staging
```

この番号は、GitHub の中での **ID** です。名前は変えられますが、ID は変わりません。もし、あなたがアカウントを消したあとに、他人が同じ名前で登録しても、ID が違うので、別人だと分かります。

> [!IMPORTANT]
> 古い記事や、AWS のドキュメントの例には、番号の付かない形（`repo:OWNER/REPO:…`）が多く残っています。あなたのリポジトリは新しいので、**番号付きの形でないと、つながりません**。

後半は、ジョブの動き方で変わります。

| ジョブの動き方 | `sub` の後半 |
|---|---|
| `environment: staging` を付けたジョブ | `environment:staging` |
| プルリクエストで動いたジョブ（environment なし） | `pull_request` |
| ブランチへの push で動いたジョブ（environment なし） | `ref:refs/heads/main` |
| タグで動いたジョブ（environment なし） | `ref:refs/tags/v1.0.0` |

> [!WARNING]
> `environment` を付けると、`sub` から **ブランチの名前が消えます**。`environment:staging` と書いてあるだけでは、どのブランチから動いたのか分かりません。そこで、この教材では 2 か所でしぼります。GitHub の environment の設定（3 節）と、信頼ポリシーの `ref`（6 節の ⑤）です。

## 3. GitHub に 2 つの environment を作る

**environment** は、GitHub の中の「デプロイ先」の設定です。だれが承認するか、どのブランチから使えるかを決められます。

> [!IMPORTANT]
> ワークフローより **先に** 作ります。ない名前の environment をジョブで使うと、GitHub が **何の守りもない environment を自動で作ってしまう** ためです。

### staging（検証環境）

1. リポジトリの **Settings** → **Environments** → **New environment** を選びます。
2. 名前に **`staging`** と入れ、**Configure environment** を選びます。
3. **Deployment branches and tags** を **Selected branches and tags** に変えます。
4. **Add deployment branch or tag rule** を選び、**Ref type** は **Branch**、名前は **`main`** にして、**Add rule** を選びます。

承認は付けません。

### production（本番環境）

1. もう一度 **New environment** を選び、名前を **`production`** にします。
2. **Required reviewers** にチェックを入れ、**自分** を加えて、**Save protection rules** を選びます。
3. **Prevent self-review**（自分で動かしたものを、自分で承認できなくする）は、**チェックしません**。1 人の実習では、だれも承認できなくなるためです。
4. **Allow administrators to bypass configured protection rules**（管理者は守りを飛ばせる）の **チェックを外します**。
5. **Deployment branches and tags** は、staging と同じように `main` だけにします。

> [!TIP]
> 2 人で実習するときは、相手を **Settings** → **Collaborators** で招待し、**Required reviewers** を相手にして、**Prevent self-review** を付けましょう。本物の現場に近くなります。

Required reviewers が見つからないときは、リポジトリが **非公開** になっていないか確かめてください（01 章 7 節）。

## 4. 自分のトークンを見る

トークンの中身を、実際に見てみましょう。`show-claims.yml` は、そのための学習用のワークフローです。AWS にはつながりません。

1. **Actions** タブ → 左の **OIDC の中身を見る** を選びます。
2. **Run workflow** → もう一度 **Run workflow** を選びます。
3. 終わったら実行を開き、2 つのジョブのログを見比べます。

`without-environment` のほうは、このように出ます（番号は、人によって違います）。

```text
iss                  https://token.actions.githubusercontent.com
aud                  sts.amazonaws.com
sub                  repo:kujira-student@1001/kujira-gelato@2002:ref:refs/heads/main
ref                  refs/heads/main
environment          （なし）
event_name           workflow_dispatch
```

`with-staging` では、`sub` のうしろが `environment:staging` に変わり、ブランチの名前が消えています。`ref` には、ブランチの名前が残っています。

同じワークフロー、同じコミットでも、**ジョブの書き方で `sub` が変わる** ことが分かりました。

> [!CAUTION]
> `scripts/show-oidc-claims.mjs` は、中身の一部だけを表示し、**トークンそのものは表示しません**。トークンは数分で切れますが、その間は、見た人がロールを引き受けられてしまいます。公開リポジトリのログに、絶対に出してはいけません。

トークンをもらえるのは、ジョブに次の権限があるときだけです。

```yaml
    permissions:
      id-token: write # OIDC のトークンをもらうため
```

`write` という名前ですが、何かを書きかえる権限ではありません。「トークンを発行してもらえる」という意味です。

## 5. リポジトリの番号を、土台の設定に書く

ここからは **教材フォルダ** に戻ります。自分のリポジトリの番号を調べます。`YOUR_NAME` は変えてください。

```bash
cd tools
python github_ids.py YOUR_NAME/kujira-gelato
```

```text
infra/cdk.json の context の 4 行を、次の値に変えてください。

    "githubOwner": "kujira-student",
    "githubOwnerId": "1001",
    "githubRepo": "kujira-gelato",
    "githubRepoId": "2002",
```

GitHub の公開の API を読むだけなので、トークンは要りません。表示された **sub の前半** が、4 節のログと同じであることを確かめてください。

`infra/cdk.json` を開き、`context` の 4 行を自分の値に変えて、保存します。

### OIDC プロバイダーが、もうあるか

GitHub の OIDC プロバイダーは、**1 つの AWS アカウントに 1 つだけ** 作れます。ほかの授業で作っているかもしれないので、確かめます。

```bash
aws iam list-open-id-connect-providers
```

- `token.actions.githubusercontent.com` が **ない** → そのままで大丈夫です
- **ある** → `infra/cdk.json` の `createOidcProvider` を `false` に変えます

## 6. 土台のコードを読む

`infra/lib/github-foundation-stack.ts` を開きます。番号順に見ていきましょう。

![ロールを引き受ける道のり](../images/role-chain.svg)

### ① 入力の確認

持ち主とリポジトリの名前に、`*` や `?` が入っていないかを調べます。信頼ポリシーに `*` がまぎれこむと、他人のリポジトリまで信頼してしまうことがあるためです。

### ② OIDC プロバイダー

```ts
new iam.OidcProviderNative(this, 'GithubOidcProvider', {
  url: `https://${ISSUER}`,
  clientIds: ['sts.amazonaws.com'], // トークンの aud（宛先）として認める値
})
```

「GitHub が発行したトークンを受け付ける」という登録です。これだけでは、まだだれも何もできません。**世界中の GitHub のリポジトリ** が、同じ発行者からトークンをもらうからです。どのリポジトリを信頼するかは、ロールの信頼ポリシーで決めます。

### ③ 信頼ポリシーの材料

```ts
const subPrefix = `repo:${props.githubOwner}@${props.githubOwnerId}/${props.githubRepo}@${props.githubRepoId}`;
```

```ts
new iam.OpenIdConnectPrincipal(provider, {
  StringEquals: {
    [`${ISSUER}:aud`]: 'sts.amazonaws.com',
    [`${ISSUER}:sub`]: `${subPrefix}:${subSuffix}`,
    ...extra,
  },
})
```

`StringEquals` は「完全に同じ」という条件です。`*` を使える `StringLike` は、使いません。

### ④ プルリクエスト用のロール

`kujira-gha-diff` は、いま AWS にあるテンプレートを **読むだけ** のロールです。

```ts
actions: ['cloudformation:GetTemplate'],
```

なぜ、こんなに小さくするのでしょうか。**プルリクエストでは、まだだれも確かめていないコードが動く** からです。変更した人が、テストの中に好きなプログラムを書けば、それがこのロールの権限で動きます。だから、悪く使われても困らない権限だけにします。

### ⑤ デプロイ用のロール

`kujira-gha-staging` と `kujira-gha-production` を作ります。信頼するのは、次の **両方** に合うトークンだけです。

- `sub` が `…:environment:staging`（または `production`）
- `ref` が `refs/heads/main`

> [!NOTE]
> `ref` のように、GitHub に特有の項目を AWS の条件に使えるようになったのは、2026 年 1 月からです。それより前の記事には「AWS では `aud` と `sub` しか使えない」と書かれています。

このロールにできることは、**たった 1 つ** です。

```ts
actions: ['sts:AssumeRole'],
resources: // cdk-kjstg-deploy-role-… と cdk-kjstg-file-publishing-role-… の 2 つだけ
```

S3 も Lambda も、直接はさわれません。**CDK が用意したロールに、着替えること** だけができます。

### CDK のブートストラップのロール

CDK でデプロイするには、先に **ブートストラップ** という準備をします。準備をすると、アカウントに、デプロイ専用のロールがいくつか作られます。

| ロール | すること |
|---|---|
| `cdk-kjstg-deploy-role-…` | CloudFormation に「このテンプレートで作って」と頼む |
| `cdk-kjstg-file-publishing-role-…` | Lambda のコードなどのファイルを、S3 に置く |
| `cdk-kjstg-cfn-exec-role-…` | **CloudFormation が** 使う。実際に S3 や Lambda を作るのは、このロール |
| `cdk-kjstg-lookup-role-…` | いまある設定を調べる（この教材では使わない） |

`kjstg` の部分を **qualifier**（目印）といいます。何も指定しないと、どのプロジェクトも同じロールを使います。この教材では、検証環境は `kjstg`、本番環境は `kjprd` と分けています。検証環境用の入口から入った人が、本番用のロールに着替えられないようにするためです。

### ⑥ CloudFormation が使う権限

ふつうにブートストラップすると、`cfn-exec-role` には **AdministratorAccess**（何でもできる権限）が付きます。どんなテンプレートでも作れるようにするためです。

でも、考えてみてください。GitHub から入った人が、`deploy-role` に着替え、好きなテンプレートを渡せるなら、**結局、何でもできてしまいます**。入口のロールだけを小さくしても、意味がありません。

そこで、お店のサイトを作るのに必要な分だけのポリシーを、環境ごとに用意します。

| まとまり | できること | しぼり方 |
|---|---|---|
| `SiteBucket` | S3 バケット | 名前が `kujirashop-staging-` で始まるものだけ |
| `ReadCdkAssets` | デプロイ用のファイルを読む | `kjstg` のバケットだけ |
| `ReadBootstrapVersion` | ブートストラップの版を読む | `kjstg` のものだけ |
| `Functions` | Lambda | 名前が `KujiraShop-staging-`・`kujira-shop-staging-` で始まるもの |
| `Logs` | ロググループ | このリージョンのもの |
| `Cdn` | CloudFront | **しぼれない**（ID が作るまで分からない） |
| `RolesOfThisStackOnly` | IAM ロール | 名前が `KujiraShop-staging-` で始まるものだけ |

> [!NOTE]
> 本番の仕事では、S3 や Lambda の `*`（何でも）も、実際に使う操作だけにしぼっていきます。ただし、しぼりすぎると、CDK の版を上げただけで失敗することがあります。この教材では「**名前でしぼる**」ことを優先しました。それでも残る穴は、06 章の最後で確かめます。

### ⑦ 出力

次に打つコマンドが、そのまま表示されるようにしてあります。

## 7. 土台をデプロイする

教材フォルダの `infra` で実行します。

```bash
cd ../infra
npm install
npx cdk deploy
```

作られる権限の一覧が表示され、`Do you wish to deploy these changes (y/n)?` と聞かれます。**だれを信頼するか** の行（`token.actions.githubusercontent.com`）に、自分のリポジトリの名前があることを確かめてから、`y` を入れます。

> [!IMPORTANT]
> `cdk.json の githubOwner / … を、自分のリポジトリの値に変えてください` という警告が出たら、いったん `n` を入れて、5 節に戻ってください。

1〜2 分で終わります。最後の **Outputs** に、ブートストラップのコマンドが 2 つ出ます（12 桁の数字は、自分のアカウント ID です）。

```text
KujiraGithubFoundation.StagingBootstrapCommand = npx cdk bootstrap aws://123456789012/ap-northeast-1 --qualifier kjstg --toolkit-stack-name CDKToolkit-kjstg --cloudformation-execution-policies arn:aws:iam::123456789012:policy/kujira-cfn-exec-staging
KujiraGithubFoundation.ProductionBootstrapCommand = npx cdk bootstrap aws://123456789012/ap-northeast-1 --qualifier kjprd --toolkit-stack-name CDKToolkit-kjprd --cloudformation-execution-policies arn:aws:iam::123456789012:policy/kujira-cfn-exec-production
```

## 8. 環境ごとにブートストラップする

`infra` フォルダのまま、**自分の画面に出た** 2 つのコマンドを、1 つずつコピーして実行します。`=` のうしろの `npx` から、行の最後までです。

それぞれ、次のように出れば成功です。

```text
 ✅  Environment aws://123456789012/ap-northeast-1 bootstrapped.
```

| 指定 | 意味 |
|---|---|
| `--qualifier` | ロールやバケットの名前に入る目印 |
| `--toolkit-stack-name` | ブートストラップのスタックの名前。分けないと、2 回目が 1 回目を上書きする |
| `--cloudformation-execution-policies` | `cfn-exec-role` に付ける権限。書かないと AdministratorAccess になる |

コンソールの **CloudFormation** で、`KujiraGithubFoundation`・`CDKToolkit-kjstg`・`CDKToolkit-kjprd` の 3 つが **CREATE_COMPLETE** になっていることを確かめます。

> [!NOTE]
> ほかの CDK の教材で作った `CDKToolkit`（目印なし）があっても、ぶつかりません。消さずに、そのまま置いておけます。

### コンソールで、作られたロールを見る

1. コンソールの **IAM** → **ロール** で `kujira-gha` を検索します。3 つのロールが出ます。
2. **`kujira-gha-production`** を開き、**信頼関係** タブを見ます。

```json
"Condition": {
  "StringEquals": {
    "token.actions.githubusercontent.com:aud": "sts.amazonaws.com",
    "token.actions.githubusercontent.com:sub": "repo:kujira-student@1001/kujira-gelato@2002:environment:production",
    "token.actions.githubusercontent.com:ref": "refs/heads/main"
  }
}
```

3 つの条件は、**すべて** 合わないといけません（AND）。1 つの条件の中に値を並べたときは、**どれか 1 つ** に合えばよくなります（OR）。

3. **許可** タブを見ます。`sts:AssumeRole` だけで、行き先のロールは 2 つです。
4. 左の **ID プロバイダー** を開くと、`token.actions.githubusercontent.com` があります。

> [!NOTE]
> コンソールの **ロールを作成** → **ウェブアイデンティティ** からも、GitHub 用のロールを作れます。組織名・リポジトリ・ブランチを入れる欄があります。便利ですが、**ブランチの欄を空のままにすると、`*`（どれでもよい）になります**。また、番号付きの新しい形になっているかも、作ったあとで必ず確かめてください。

## 9. 信頼ポリシーの実験室

ここで、**広すぎる信頼ポリシー** が、なぜ危ないのかを確かめます。本物の AWS で試すと危険なので、手元の道具 `trust_lab.py` を使います。

`trust-examples/` に、よい例と悪い例の信頼ポリシーがあります。いろいろなトークンを見せたら、引き受けられるかどうかを判定します。

```bash
cd ../tools
python trust_lab.py ../trust-examples --show-sub
```

### 悪い例 1：`aud` しか見ていない

`bad-1-aud-only.json` です。

```json
"StringEquals": {
  "token.actions.githubusercontent.com:aud": "sts.amazonaws.com"
}
```

```text
  ○ 許可  [他人] 名前がよく似た持ち主のリポジトリ   ★ 危険！
  ○ 許可  [他人] まったく関係のないリポジトリ   ★ 危険！
```

`aud` は「AWS に見せるため」という意味しかありません。**GitHub を使う人なら、だれでも** このロールを引き受けられます。

> [!NOTE]
> いまの IAM は、GitHub を信頼するロールを作ったり変えたりするとき、`sub`（または `job_workflow_ref`）の条件がないと **エラーで断ります**。それでも、決まりができる前に作られた古いロールには、残っていることがあります。会社のアカウントでは、一度点検してみる価値があります。

### 悪い例 2：持ち主の名前のうしろが `*`

`bad-2-owner-wildcard.json` です。

```json
"StringLike": {
  "token.actions.githubusercontent.com:sub": "repo:kujira-student*"
}
```

「自分のリポジトリなら、どれでもよい」つもりで書いたのでしょう。でも、`kujira-student-fan` という、**別の人** も合ってしまいます。似た名前のアカウントは、だれでもすぐに作れます。

### 悪い例 3：リポジトリのうしろが `*`

`bad-3-repo-wildcard.json` です。

```json
"StringLike": {
  "token.actions.githubusercontent.com:sub": "repo:kujira-student@1001/kujira-gelato@2002:*"
}
```

他人は入れません。これで十分に見えます。ところが、判定の表をよく見てください。

```text
  ○ 許可  [自分] 作業用ブランチから staging へのデプロイ
  ○ 許可  [自分] 作業用ブランチへの push
  ○ 許可  [自分] プルリクエスト
```

**まだだれも確かめていないコード** からも、このロールを使えます。これが本番用のロールなら、承認もテストも、すべて飛びこえられます。リポジトリに書き込める人が 1 人でもだまされたら、本番まで届きます。

### 悪い例 4：古い形

`bad-4-old-format.json` は、番号のない、古い形の `sub` です。**だれも引き受けられません**。安全ですが、動きません。インターネットの記事をそのまま写すと、よくこうなります。

### よい例

`good-staging.json` を見ると、許可は 1 行だけです。

```text
■ good-staging.json
  － 拒否  [自分] main への push（environment なし）
  ○ 許可  [自分] main から staging へのデプロイ
  － 拒否  [自分] main から production へのデプロイ
  － 拒否  [自分] 作業用ブランチから staging へのデプロイ
```

### 自分のロールを判定する

いま作った、本物の信頼ポリシーも判定してみましょう。`--owner` と `--repo` は、5 節で調べた自分の値に変えてください。

```bash
aws iam get-role --role-name kujira-gha-production --query Role.AssumeRolePolicyDocument --output json > my-trust.json
python trust_lab.py my-trust.json --owner "YOUR_NAME@1001" --repo "kujira-gelato@2002"
```

許可が「main から production へのデプロイ」の 1 行だけなら、正しくしぼれています。`my-trust.json` は、終わったら消してかまいません。

> [!NOTE]
> `trust_lab.py` は、本当の IAM の判定の、ごく一部だけをまねた学習用の道具です。`StringEquals` と `StringLike` のほかは、判定せずに止まります。

## 10. アカウント ID を GitHub に登録する

ワークフローは、引き受けるロールの名前（ARN）を知る必要があります。ARN には、アカウント ID が入っています。

```yaml
role-to-assume: arn:aws:iam::${{ secrets.AWS_ACCOUNT_ID }}:role/kujira-gha-staging
```

1. リポジトリの **Settings** → **Secrets and variables** → **Actions** を開きます。
2. **Secrets** タブで **New repository secret** を選びます。
3. **Name** は **`AWS_ACCOUNT_ID`**、**Secret** は自分の 12 桁のアカウント ID にして、**Add secret** を選びます。

> [!NOTE]
> アカウント ID は、パスワードのような秘密の値ではありません。知られただけで、入られることはありません。それでも Secrets に入れるのは、**ログに出たときに `***` にかくしてくれる** からです。公開リポジトリなので、出さずにすむものは出さないようにします。

これで、つなぐ準備ができました。次の章で、スイッチを入れます。

---

## ✅ チェックリスト

- [ ] `staging` と `production` の environment を作り、どちらも `main` だけに限った
- [ ] `production` に、承認する人（Required reviewers）を付けた
- [ ] `show-claims.yml` で、environment の有無で `sub` が変わることを見た
- [ ] `KujiraGithubFoundation`・`CDKToolkit-kjstg`・`CDKToolkit-kjprd` の 3 つのスタックができた
- [ ] `trust_lab.py` で、自分の本番用ロールの許可が 1 行だけであることを確かめた
- [ ] Secrets に `AWS_ACCOUNT_ID` を登録した

## 💡 考えてみよう

1. プルリクエスト用のロール（`kujira-gha-diff`）の `sub` は `…:pull_request` です。フォークした他人が、プルリクエストを送ってきたら、このロールを使えるでしょうか？
2. リポジトリの名前を `kujira-gelato` から `gelato-site` に変えたら、デプロイはどうなるでしょうか？ どう直せばよいでしょうか？

<details>
<summary>解答例</summary>

1. 使えません。フォークからのプルリクエストで動くジョブには、書き込みの権限が渡されず、`id-token: write` も効かないので、**トークンをもらえない** からです（設定で変えないかぎり）。`pr.yml` では、そもそもフォークのときに `diff` ジョブを動かさないようにもしています。守りが 2 つ重なっています（06 章）。
2. `sub` の中の名前が変わるので、信頼ポリシーと合わなくなり、`Not authorized to perform sts:AssumeRoleWithWebIdentity` で失敗します。`infra/cdk.json` の `githubRepo` を新しい名前に変えて、`npx cdk deploy` をやり直します。ID は同じままです。「動かなくなる」のは困りますが、**名前が違うものを勝手に信頼しない** という、正しい動きです。

</details>

[← 03 最初のワークフロー](03-first-workflow.md) ｜ [目次](../README.md) ｜ [次へ：05 検証・承認・本番 →](05-deploy-pipeline.md)
