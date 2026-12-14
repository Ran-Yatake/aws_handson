# 08 後片付け（必ず実施）

[← 07 CloudFront と WAF](07-waf-mfa-groups.md) ｜ [目次](../README.md) ｜ [次へ：09 発展課題 →](09-next-steps.md)

## この章のゴール

- **2 つのリージョン**（東京と us-east-1）のスタックを削除する
- リソースが残っていないことを、コンソールで確かめる
- この教材で、何に・どのように費用がかかるかを説明できる

---

> [!WARNING]
> **AWS WAF は、使っていなくても月額の固定料金がかかります**（ウェブ ACL 1 つと、その中のルールごと。存在している時間の分だけ）。リクエストが 1 つもなくてもかかります。
> 実習が終わったら、**その日のうちに** この章を実施してください。

## 1. 削除の流れ

![後片付けの流れ](../images/cleanup.svg)

| 順番 | やること | 場所 |
|---|---|---|
| 1 | `npx cdk destroy --all` で 2 つのスタックを削除 | ターミナル（`infra` フォルダ） |
| 2 | 東京リージョンで、リソースが残っていないか確認 | コンソール（東京） |
| 3 | us-east-1 で、WAF のスタックとウェブ ACL が消えたか確認 | コンソール（us-east-1） |
| 4 | 残ったロググループなどを確認 | コンソール（東京・us-east-1） |
| 5 | 認証アプリの登録を消す（任意） | スマートフォン |

## 2. スタックを削除する

`infra` フォルダで、次のコマンドを実行します。

```bash
cd infra
npx cdk destroy --all
```

`Are you sure you want to delete: ServerlessAuthAppStack, ServerlessAuthWafStack (y/n)?` と聞かれたら、`y` を入力します。

- 先に東京の `ServerlessAuthAppStack`、次に us-east-1 の `ServerlessAuthWafStack` の順に削除されます。WAF のウェブ ACL は、CloudFront から外れるまで削除できないためです。
- **CloudFront の削除に時間がかかる** ので、全体で **10〜20 分ほど** かかります。

削除されるものは、次のとおりです。

| スタック | 削除されるもの |
|---|---|
| `ServerlessAuthAppStack`（東京） | **Cognito のユーザープール（登録したユーザーごと）**・グループ・ドメイン、API Gateway、Lambda、**DynamoDB のテーブル（データごと）**、S3 バケット（中身ごと）、CloudFront、Lambda のロググループ |
| `ServerlessAuthWafStack`（us-east-1） | **WAF のウェブ ACL** |

> [!NOTE]
> 学習用に、ユーザープール・テーブル・バケットは `RemovalPolicy.DESTROY` にしてあるので、中身ごと削除されます。本番では、間違って消さないように `RETAIN` にするのが基本です。

> [!TIP]
> 07 章で `cdk.json` の `mfa` を `REQUIRED` に変えたままでも、削除には影響ありません。教材を最初からやり直すときは `OPTIONAL` に戻しておきましょう。

## 3. 削除できたか確かめる

### 東京リージョン

AWS マネジメントコンソールで、リージョンを **東京** にして確認します。

- [ ] **CloudFormation**：`ServerlessAuthAppStack` がない（「削除済み」のフィルターでは表示されてもよい）
- [ ] **Amazon Cognito**：ユーザープール `serverless-auth-app-users` がない
- [ ] **DynamoDB**：テーブル `serverless-auth-app-main` がない
- [ ] **API Gateway**：`serverless-auth-app-api` がない
- [ ] **Lambda**：`serverless-auth-app-` で始まる関数がない
- [ ] **CloudFront**（グローバル）：この教材のディストリビューションがない

### us-east-1（バージニア北部）

リージョンを **米国東部（バージニア北部）us-east-1** に切り替えます。

- [ ] **CloudFormation**：`ServerlessAuthWafStack` がない
- [ ] **WAF & Shield**：ウェブ ACL（保護パック）`serverless-auth-app-web-acl` がない（リージョンの選択で **グローバル（CloudFront）** を選んで確認）

> [!IMPORTANT]
> **WAF のウェブ ACL が残っていると、固定料金がかかり続けます**。必ず us-east-1（グローバル）でも確認してください。

### 残ることがあるもの

- **CloudWatch のロググループ**：CDK が内部で作る Lambda（`BucketDeployment` や、リージョンをまたぐ参照のためのカスタムリソース）のロググループが、`/aws/lambda/ServerlessAuth...` のような名前で残ることがあります。東京と us-east-1 の **CloudWatch** → **ロググループ** で探し、残っていれば選んで削除してください（保存量に応じたわずかな費用です）。
- **CDK のブートストラップ**（`CDKToolkit` スタックと、その S3 バケット）：ほかの CDK の教材でも使うので、残しておいてかまいません。費用はほとんどかかりません。

## 4. 認証アプリの登録を消す（任意）

07 章で登録した認証アプリの項目（`serverless-auth-app` などの名前）は、ユーザープールを削除したので、もう使えません。認証アプリから削除しておきましょう。

## 5. 費用のかかり方

| サービス | 費用のかかり方 | この教材での目安 |
|---|---|---|
| **AWS WAF** | **ウェブ ACL ごと・ルールごとの月額（時間割り）** + リクエスト数 | **使っていなくてもかかる**。放置すると 1 か月で千円前後になることがある |
| Amazon Cognito（Essentials） | 月間のアクティブユーザー数（無料利用枠あり） | 数人なら、ほぼかからない |
| Amazon CloudFront | 転送量・リクエスト数（無料利用枠あり） | ごくわずか |
| Amazon API Gateway（HTTP API） | リクエスト数 | ごくわずか |
| AWS Lambda | リクエスト数・実行時間（無料利用枠あり） | ごくわずか |
| Amazon DynamoDB（オンデマンド） | 読み書きの回数・保存量 | ごくわずか |
| Amazon S3 | 保存量・リクエスト数 | ごくわずか |
| CloudWatch Logs | ログの保存量 | ごくわずか |

- 実習の間だけなら、全体で **数十円〜数百円程度** のことがほとんどです。
- 料金は変わることがあるので、正確な金額は各サービスの公式料金ページで確認してください。
- 数日後に **Billing and Cost Management** の **請求書** や **Cost Explorer** で、費用が増え続けていないかを確認しましょう。

---

## ✅ チェックリスト

- [ ] `npx cdk destroy --all` が成功した
- [ ] 東京リージョンに、この教材のリソースが残っていない
- [ ] us-east-1（グローバル）に、WAF のウェブ ACL が残っていない
- [ ] 残ったロググループを確認した
- [ ] 数日後に、請求の画面で費用を確認する予定を立てた

## 💡 考えてみよう

- WAF のように「存在しているだけで費用がかかる」サービスと、Lambda のように「使った分だけ費用がかかる」サービスがあります。学習用の環境では、それぞれどう扱うのがよいでしょうか？
- 本番のユーザープールを間違って削除すると、何が起きるでしょうか？ 防ぐには、どんな設定が使えるでしょうか？

<details>
<summary>解答例</summary>

- 存在しているだけで費用がかかるもの（WAF のウェブ ACL など）は、**使う日だけ作り、終わったらすぐ消す** のが基本です。この教材では、`enableWaf` を `false` にして、WAF なしでデプロイすることもできます。使った分だけのものは、置いておいても費用はわずかですが、使わないなら消しておくほうが安全です（設定のミスで公開されたままになる、などの心配もなくなります）。
- 登録したユーザー（パスワードや MFA の登録を含む）がすべて消え、利用者は **だれもログインできなく** なります。同じ名前で作り直しても、`sub` が変わるので、DynamoDB のデータ（ボードのメンバーなど）と結び付かなくなります。CDK の `removalPolicy: RETAIN`（スタックを消してもユーザープールを残す）や、ユーザープールの **削除保護**（`deletionProtection`）を使って防ぎます。

</details>

[← 07 CloudFront と WAF](07-waf-mfa-groups.md) ｜ [目次](../README.md) ｜ [次へ：09 発展課題 →](09-next-steps.md)
