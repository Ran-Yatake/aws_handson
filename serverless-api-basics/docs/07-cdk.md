# 07 答え合わせ：同じ構成をコードで作る（CDK）

[← 06 ブラウザから使う](06-cors-throttling.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)

## この章のゴール

- **AWS CDK** が何をするもので、コンソールでの作業とどう違うかを説明できる
- `infra/` の CDK のコード ①〜⑨ を読み、コンソールで作ったものとの **対応** がわかる
- CDK でスタックをデプロイし、**同じ Lambda のコード** で、画面から API を使えた

---

## 1. CDK とは

**AWS CDK（Cloud Development Kit）** は、AWS の構成を **プログラム（この教材では TypeScript）** で書くための道具です。CDK のコードは、`cdk synth` で **CloudFormation のテンプレート**（構成の設計書）に変換され、`cdk deploy` で **CloudFormation** がその通りにリソースを作ります。このように、構成をコードで管理することを **Infrastructure as Code（IaC）** と呼びます。

| | コンソール（03〜06 章） | CDK（この章） |
|---|---|---|
| 作り方 | 画面をクリックして 1 つずつ | コードに書いて、コマンド 1 つで |
| もう一度作る | 同じ手順をもう一度（間違えやすい） | 同じコードで **何度でも同じもの** |
| 何を作ったかの記録 | 自分のメモ頼み | **コードそのものが記録**（Git でレビュー・履歴） |
| 消すとき | 作った順の逆に 1 つずつ（ロググループなどを消し忘れやすい） | `cdk destroy` で **まとめて** |

CDK の基本（ブートストラップ・synth・deploy）は、入門編「[はじめての EC2 で Web サイトを公開しよう](../../ec2-web-hosting/docs/07-cdk.md)」の 07 章でも説明しています。

## 2. 準備

この章では、**自分の PC** で CDK を動かします。

| ツール | バージョンの目安 | 確認コマンド |
|---|---|---|
| Node.js | 22 以上（LTS 推奨） | `node --version` |
| AWS CLI | v2（02 章で設定済み） | `aws sts get-caller-identity` |

`infra` フォルダで、必要なパッケージを入れます。

```bash
cd serverless-api-basics/infra
npm install
```

**CDK のブートストラップ**（CDK がデプロイに使う S3 バケットや IAM ロールを、アカウントとリージョンに 1 回だけ作る作業）をします。ほかの教材でブートストラップ済みなら、もう一度実行しても問題ありません。

```bash
npx cdk bootstrap
```

> [!NOTE]
> Lambda のコード（`lambda/notices/`）は、CDK が **zip にして** ブートストラップの S3 バケットにアップロードし、そこから Lambda にデプロイします。Python の標準ライブラリと、Lambda に最初から入っている boto3 しか使っていないので、**Docker やパッケージのインストールは不要** です。

## 3. コードを読む

ファイルは 3 つです。

| ファイル | 役割 |
|---|---|
| `infra/cdk.json` | 設定値（リージョン・CORS で許可するオリジン・メモリ・タイムアウト・スロットリング） |
| `infra/bin/app.ts` | 設定を読み、スタック `ServerlessApiBasicsStack` を作る |
| `infra/lib/serverless-api-basics-stack.ts` | 本体。①〜⑨ の番号のコメントがある |

![コンソール編と CDK 版の対応](../images/console-vs-cdk.svg)

`infra/lib/serverless-api-basics-stack.ts` を開き、番号ごとに読んでいきましょう。

### ① 共通の設定：名前の先頭とタグ

```ts
const project = 'serverless-api-basics';
Tags.of(this).add('Project', project);
```

スタックの中のすべてのリソースに `Project=serverless-api-basics` のタグが付きます。名前は `serverless-api-basics-…` なので、コンソール編の `sorairo-…` とぶつかりません。

### ② DynamoDB テーブル

```ts
const table = new dynamodb.TableV2(this, 'NoticesTable', {
  tableName: `${project}-notices`,
  partitionKey: { name: 'noticeId', type: dynamodb.AttributeType.STRING },
  billing: dynamodb.Billing.onDemand(),
  removalPolicy: RemovalPolicy.DESTROY,
});
```

04 章と同じ **パーティションキー `noticeId`（文字列）・オンデマンド** です。`removalPolicy: DESTROY` は、`cdk destroy` のときに **データごとテーブルを消す** 設定です（**学習用**。本番では、うっかり消さないように `RETAIN` にします）。

> [!NOTE]
> `TableV2` は、CloudFormation では `AWS::DynamoDB::GlobalTable`（レプリカが東京だけのグローバルテーブル）として作られます。あとから別のリージョンにレプリカを足しやすい、新しい書き方です。

### ③ ロググループ

```ts
const logGroup = new logs.LogGroup(this, 'NoticesApiLogs', {
  logGroupName: `/aws/lambda/${project}-notices-api`,
  retention: logs.RetentionDays.ONE_WEEK,
  removalPolicy: RemovalPolicy.DESTROY,
});
```

コンソール編では、関数を動かしたときに **Lambda が自動で** ロググループを作り、保存期間は「失効しない」でした（03 章で手で 1 週間にしました）。CDK では **先に自分で作って**、保存期間と、消し方を決めています。

### ④ 実行ロール

```ts
const role = new iam.Role(this, 'NoticesApiRole', {
  roleName: `${project}-notices-api-role`,
  assumedBy: new iam.ServicePrincipal('lambda.amazonaws.com'),          // 信頼ポリシー
  managedPolicies: [
    iam.ManagedPolicy.fromAwsManagedPolicyName('service-role/AWSLambdaBasicExecutionRole'), // ログ
  ],
});
role.addToPolicy(new iam.PolicyStatement({
  actions: ['dynamodb:Scan', 'dynamodb:GetItem', 'dynamodb:PutItem', 'dynamodb:DeleteItem'],
  resources: [table.tableArn],                                          // このテーブルだけ
}));
```

04 章の「基本的な Lambda アクセス権限で作られたロール」＋「インラインポリシー `sorairo-notices-dynamodb`」と同じ中身です。`resources` に **`table.tableArn`** と書くと、デプロイのときに **本当のテーブルの ARN** が入るので、アカウント ID を手で書き換える必要がありません。

> [!TIP]
> CDK には `table.grantReadWriteData(fn)` という便利な書き方もあり、1 行で読み書きの権限を付けられます。ただし、`BatchWriteItem`・`UpdateItem`・`Query` など、この関数が使わない操作も含まれます。この教材では、04 章と同じ **4 つの操作だけ** になるように、自分で書いています。

### ⑤ Lambda 関数

```ts
const fn = new lambda.Function(this, 'NoticesApiFn', {
  functionName: `${project}-notices-api`,
  runtime: lambda.Runtime.PYTHON_3_13,
  code: lambda.Code.fromAsset(path.join(__dirname, '..', '..', 'lambda', 'notices')),
  handler: 'lambda_function.lambda_handler',
  memorySize: props.lambdaMemoryMb,                       // 256
  timeout: Duration.seconds(props.lambdaTimeoutSeconds),  // 10
  role,
  logGroup,
  environment: { TABLE_NAME: table.tableName, MAX_NOTICES: '50', CLUB_NAME: props.clubName },
});
```

| コード | コンソールの操作（03・04 章） |
|---|---|
| `runtime: PYTHON_3_13` | ランタイム：Python 3.13 |
| `code: fromAsset(lambda/notices)` | コードエディタに貼り付けて **Deploy**（**同じファイル**） |
| `handler` | ランタイム設定のハンドラ（`lambda_function.lambda_handler`） |
| `memorySize`・`timeout` | 一般設定：メモリ 256 MB・タイムアウト 10 秒 |
| `role` | 実行ロール |
| `logGroup` | （コンソールでは自動作成） |
| `environment` | 環境変数。`TABLE_NAME` には ② のテーブル名が **自動で** 入る |

> [!NOTE]
> **予約済み同時実行数**（`reservedConcurrentExecutions`）は設定していません。06 章で見たとおり、同時実行数の上限が小さい新しいアカウントでは、**デプロイが失敗** することがあるためです。呼ばれすぎは、⑧ のステージのスロットリングで防ぎます。

### ⑥ HTTP API と CORS

```ts
const httpApi = new apigwv2.HttpApi(this, 'HttpApi', {
  apiName: `${project}-api`,
  createDefaultStage: false,   // ステージは ⑧ で作る
  corsPreflight: {
    allowOrigins: props.allowedOrigins,   // cdk.json の allowedOrigins
    allowMethods: [apigwv2.CorsHttpMethod.GET, apigwv2.CorsHttpMethod.POST, apigwv2.CorsHttpMethod.DELETE],
    allowHeaders: ['content-type'],
    maxAge: Duration.minutes(10),
  },
});
```

06 章の CORS の設定と同じです。`cdk.json` の `allowedOrigins` は、`http://localhost:8000,http://127.0.0.1:8000` です。

### ⑦ ルートと統合

```ts
const integration = new HttpLambdaIntegration('NoticesIntegration', fn, {
  payloadFormatVersion: apigwv2.PayloadFormatVersion.VERSION_2_0,
});
httpApi.addRoutes({ path: '/notices', methods: [apigwv2.HttpMethod.GET], integration });
httpApi.addRoutes({ path: '/notices', methods: [apigwv2.HttpMethod.POST], integration });
httpApi.addRoutes({ path: '/notices/{noticeId}', methods: [apigwv2.HttpMethod.DELETE], integration });
```

05 章の 3 つのルートです。`HttpLambdaIntegration` は、**API Gateway が関数を呼んでよいというリソースベースのポリシー**（`AWS::Lambda::Permission`）も自動で作ります。コンソールで統合を選んだときに、自動で付いたのと同じです。

### ⑧ ステージとスロットリング

```ts
const stage = new apigwv2.HttpStage(this, 'DefaultStage', {
  httpApi,
  stageName: '$default',
  autoDeploy: true,
  throttle: { rateLimit: props.throttleRateLimit, burstLimit: props.throttleBurstLimit }, // 10 / 5
});
```

06 章の「デフォルトのルートスロットリング（レート 10・バースト 5）」と同じです。**認証のない公開 API** なので、CDK 版では **最初からスロットリングを付けて** デプロイします。

### ⑨ 出力

デプロイが終わると、**API の URL**・**`/notices` の URL**・**テーブル名**・**関数名**・**ロググループ名** が表示されます。

## 4. synth で CloudFormation のテンプレートを見る

```bash
npx cdk synth
```

画面に、CDK が作った CloudFormation のテンプレート（YAML）が表示されます。次のものを探してみましょう。

- `AWS::DynamoDB::GlobalTable`（`BillingMode: PAY_PER_REQUEST`、`KeySchema` の `noticeId`）
- `AWS::IAM::Role`（`AssumeRolePolicyDocument` の `lambda.amazonaws.com`）と `AWS::IAM::Policy`（4 つの操作）
- `AWS::Lambda::Function`（`Runtime: python3.13`、`Environment`、`LoggingConfig`）
- `AWS::ApiGatewayV2::Api`（`CorsConfiguration`）・`AWS::ApiGatewayV2::Route`（`RouteKey: GET /notices` など 3 つ）
- `AWS::Lambda::Permission`（`Principal: apigateway.amazonaws.com`）
- `AWS::ApiGatewayV2::Stage`（`DefaultRouteSettings` の `ThrottlingRateLimit: 10`）

> [!NOTE]
> `cdk synth` は、**AWS の認証情報なしでも動きます**（AWS に問い合わせる処理を使っていないため）。

## 5. デプロイする

```bash
npx cdk deploy
```

IAM のロールや権限を作ることの確認（`Do you wish to deploy these changes (y/n)?`）が表示されたら、内容を見て `y` を入力します。**1〜3 分** ほどで終わり、次のように出力されます。

```text
 ✅  ServerlessApiBasicsStack

Outputs:
ServerlessApiBasicsStack.ApiUrl = https://xyz987wvut.execute-api.ap-northeast-1.amazonaws.com/
ServerlessApiBasicsStack.FunctionName = serverless-api-basics-notices-api
ServerlessApiBasicsStack.LogGroupName = /aws/lambda/serverless-api-basics-notices-api
ServerlessApiBasicsStack.NoticesUrl = https://xyz987wvut.execute-api.ap-northeast-1.amazonaws.com/notices
ServerlessApiBasicsStack.TableName = serverless-api-basics-notices
```

### 動作を確かめる

1. `NoticesUrl` をブラウザで開きます。`{"club": "そらいろクラブ", "count": 0, "items": [], ...}` が表示されます（新しいテーブルなので空です）。
2. `tools` フォルダで、サンプルを投稿します。

```bash
python seed.py https://xyz987wvut.execute-api.ap-northeast-1.amazonaws.com
```

3. 06 章の画面（`http://localhost:8000/`）の **① API の URL** を、CDK の `ApiUrl` に書き換えて **保存して読み込む** を押します。CORS も最初から設定されているので、そのまま一覧・投稿・削除ができます。
4. `burst.py` を `--requests 20 --concurrency 5` で実行し、スロットリング（レート 10・バースト 5）で、一部が **429** になることがあるのを確かめます。
5. コンソールの **CloudFormation** → **スタック** → `ServerlessApiBasicsStack` → **リソース** タブで、作られたものの一覧を見ます。

> [!TIP]
> スロットリングの値を変えて試したいときは、`npx cdk deploy -c throttleRateLimit=1 -c throttleBurstLimit=2` のように、`-c` で `cdk.json` の値を上書きできます。試したら、`npx cdk deploy` で元の値に戻しましょう。

## 6. 対応表：コンソールで作ったもの ⇔ CDK

| コンソール編（03〜06 章） | CDK（`serverless-api-basics-stack.ts`） | 違い |
|---|---|---|
| `sorairo-hello`（練習用の関数） | （作らない） | テストイベント・タイムアウトなどの体験はコンソール編だけ |
| `sorairo-notices`（テーブル） | ② `dynamodb.TableV2`（`serverless-api-basics-notices`） | 同じキー・同じモード。`cdk destroy` でデータごと消える |
| ロググループ（自動作成・03 章で 1 週間に変更） | ③ `logs.LogGroup`（1 週間） | CDK では先に作り、`cdk destroy` で消える |
| `sorairo-notices-api-role-xxxxxxxx` ＋ `sorairo-notices-dynamodb` | ④ `iam.Role`（`serverless-api-basics-notices-api-role`） | 同じ権限。ARN は自動で入る |
| `sorairo-notices-api`（コードは貼り付け） | ⑤ `lambda.Function`（`serverless-api-basics-notices-api`） | **同じ `lambda_function.py`**。環境変数のテーブル名だけ違う |
| CORS の設定（06 章） | ⑥ `corsPreflight` | 同じ値（`127.0.0.1:8000` も最初から許可） |
| ルート 3 つ・統合（05 章） | ⑦ `addRoutes` ＋ `HttpLambdaIntegration` | リソースベースのポリシーも自動 |
| `$default`・自動デプロイ・スロットリング（06 章） | ⑧ `HttpStage`（レート 10・バースト 5） | 最初からスロットリング付き |
| 予約済み同時実行数（06 章・任意） | （設定しない） | 新しいアカウントでデプロイが失敗しないように |

---

## ✅ チェックリスト

- [ ] IaC のよいところを 2 つ以上言える
- [ ] コードの ①〜⑨ と、コンソールの操作の対応がわかる
- [ ] `npx cdk synth` で、Lambda・API・ルート・権限のリソースを見つけた
- [ ] `npx cdk deploy` が成功し、`NoticesUrl` で JSON が表示された
- [ ] 06 章の画面の URL を CDK 版に変えて、一覧・投稿・削除ができた

## 💡 考えてみよう

- `lambda/notices/lambda_function.py` を 1 行直して `npx cdk deploy` すると、何が起きるでしょうか。コンソール編で同じことをするときと比べてみましょう。
- CDK でデプロイしたあと、コンソールで `serverless-api-basics-notices-api` の **環境変数を手で変えた** ら、どうなるでしょうか。次に `cdk deploy` したときは？

<details>
<summary>解答例</summary>

- CDK がコードの変化に気づき、新しい zip をアップロードして、**関数のコードだけを更新** します（テーブルや API はそのまま）。コンソール編では、コードエディタに貼り付け直して **Deploy** を押す必要があり、どのファイルのどの版を貼ったかの記録も残りません。CDK なら、**Git の履歴** で「いつ・だれが・何を変えたか」がわかります。なお、コードを変えると実行環境が作り直されるので、次の呼び出しは **コールドスタート** になります。
- コンソールでの変更はすぐに効きますが、CloudFormation が知らない変更（**ドリフト**）になります。次に `cdk deploy` したとき、関数の設定に変更があれば、**コードに書かれた値で上書き** され、手で変えた値は消えることがあります（変更がなければ、手で変えた値が残ることもあります）。IaC にしたら、**変更はコードで行う** のが原則です。CloudFormation の **ドリフトの検出** で、手作業の変更を見つけられます。

</details>

## 📝 SAA 試験のポイント

- **CloudFormation**（と、その上の CDK）は IaC。**同じ環境を何度でも・別のリージョンやアカウントにも** 作れる。**ドリフトの検出** で手作業の変更を見つけられる。サーバーレスでは、CloudFormation を簡単に書ける **AWS SAM** もよく使われる。
- 本番のデータを持つリソース（DynamoDB・S3 など）は、スタックを消してもデータが残るように **DeletionPolicy: Retain**（CDK の `RemovalPolicy.RETAIN`）にする。
- **最小権限** は IaC でも同じ。`grant…` の便利なメソッドは手軽だが、付く権限の範囲を確かめる。
- API Gateway → Lambda の呼び出しには、Lambda 側の **リソースベースのポリシー**（`lambda:InvokeFunction`、プリンシパル `apigateway.amazonaws.com`）が必要。
- Lambda の **ロググループの保存期間** を決めておく（既定は無期限）。CloudWatch Logs の費用は、**取り込み量と保存量**。

[← 06 ブラウザから使う](06-cors-throttling.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)
