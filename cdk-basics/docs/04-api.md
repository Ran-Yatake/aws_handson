# 04 API を育てる：アセット・権限・HTTP API

[← 03 最初のスタック](03-first-stack.md) ｜ [目次](../README.md) ｜ [次へ：05 安全な更新 →](05-safe-updates.md)

## この章のゴール

- DynamoDB の表・Lambda・HTTP API をスタックに足し、ブラウザで **おすすめ本のページ** を開けた
- **アセット** が何で、名前がなぜハッシュなのかを説明できる
- `grants.readData()` などで **最小権限** を付け、できたポリシーをテンプレートで確かめた
- Lambda のプログラムだけを変えたときの `cdk diff` を読めた

この章の終わりの形は、`steps/04-api/` にあります。

---

> [!NOTE]
> 料金：DynamoDB・Lambda・HTTP API は、**使った回数** で課金されます。実習の回数なら **ほぼ 0 円** です。時間課金のものはありません。

コマンドは、03 章と同じ `work/` フォルダで実行します。

## 1. これから足すもの

| 番号 | 足すもの | 部品 |
|---|---|---|
| ② | 本のデータを入れる表 | `dynamodb.TableV2` |
| ③ | 表紙の画像を、バケットへ送る | `s3deploy.BucketDeployment` |
| ④ | API の本体（Lambda）と、ログの置き場所 | `lambda.Function`・`logs.LogGroup` |
| ⑤ | Lambda が、表とバケットを **読む** 権限 | `grants.readData`・`grants.read` |
| ⑥ | インターネットからの入り口 | `apigwv2.HttpApi` |
| ⑦ | 出力（API の URL など） | `cdk.CfnOutput` |

**2 回に分けて** デプロイします。まず ②③ とその出力、次に ④⑤⑥ です。小さく分けると、失敗したときに原因を探しやすくなります。

## 2. 表と、表紙の画像（1 回目）

`work/lib/books-stack.ts` の `import` を、次のように増やします（この章で使うものを、全部入れておきます）。

```typescript
import * as path from 'path';
import * as cdk from 'aws-cdk-lib';
import * as apigwv2 from 'aws-cdk-lib/aws-apigatewayv2';
import { HttpLambdaIntegration } from 'aws-cdk-lib/aws-apigatewayv2-integrations';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as s3 from 'aws-cdk-lib/aws-s3';
import * as s3deploy from 'aws-cdk-lib/aws-s3-deployment';
import { Construct } from 'constructs';

// アセット（一緒に送るファイル）の場所
const LAMBDA_DIR = path.join(__dirname, '../lambda/book_api');
const COVERS_DIR = path.join(__dirname, '../assets/covers');
```

`path.join(__dirname, '../lambda/book_api')` は、「**このファイル（lib/books-stack.ts）のある場所** から見て、1 つ上の `lambda/book_api`」という意味です。どのフォルダでコマンドを打っても、同じ場所を指します。

次に、① のバケットの下（`CfnOutput` の上）に、② と ③ を足します。

```typescript
    // ② 本のデータを入れる表
    const table = new dynamodb.TableV2(this, 'Books', {
      partitionKey: { name: 'bookId', type: dynamodb.AttributeType.STRING },
      billing: dynamodb.Billing.onDemand(),
      removalPolicy: cdk.RemovalPolicy.DESTROY,
    });

    // ③ 手元の表紙の画像を、デプロイのたびにバケットへ送る
    new s3deploy.BucketDeployment(this, 'UploadCovers', {
      sources: [s3deploy.Source.asset(COVERS_DIR)],
      destinationBucket: covers,
      logGroup: new logs.LogGroup(this, 'UploadCoversLogs', {
        retention: logs.RetentionDays.ONE_WEEK,
        removalPolicy: cdk.RemovalPolicy.DESTROY,
      }),
    });
```

いちばん下の `CfnOutput` の後に、表の名前の出力も足します。`tools/books.py` が、この出力を見て、表の名前を調べます。

```typescript
    new cdk.CfnOutput(this, 'BooksTableName', { value: table.tableName });
```

### ② 表

| 設定 | 意味 |
|---|---|
| `TableV2` | DynamoDB の表の、新しいほうの L2。テンプレートでは `AWS::DynamoDB::GlobalTable` になる（リージョンが 1 つでも同じ） |
| `partitionKey` | 1 件を見分けるキー。`bookId` という名前の文字列 |
| `billing: onDemand()` | 読み書きした回数だけ課金。`TableV2` では、書かなくてもこれになる |
| `removalPolicy: DESTROY` | 練習用なので、スタックと一緒に消す |

### ③ 表紙の画像を送る

`BucketDeployment` は、**手元のフォルダの中身を、バケットに送る** 部品です。`cdk deploy` のときに、CDK が用意した Lambda が動いて、ファイルを入れてくれます。

`logGroup` には、その Lambda のログの置き場所を渡しています。渡さないと、Lambda が **保存期間なし（ずっと残る）** のロググループを自分で作り、スタックを消しても残ってしまいます。

> [!TIP]
> `new logs.LogGroup(…)` を、設定の中に直接書いています。**名前を付けて後で使う必要がないときは**、このように中に書いても同じです。

差分を見てから、デプロイします。

```bash
npx cdk diff
npx cdk deploy
```

権限の確認が出たら、読んでから `y` を押します。終わったら、コンソールの **S3** で、`mikazukibooks-covers…` のバケットを開いてください。`moon-cafe.svg` など 6 つのファイルが入っています。

## 3. アセット：一緒に送る荷物

`cdk deploy` の途中で、`Publishing …` のような表示が出たはずです。CDK は、`assets/covers/` を zip にして、**bootstrap で作ったバケット** に送っています。この「一緒に送るファイル」を **アセット** と呼びます。

| 部品 | アセットになるもの |
|---|---|
| `s3deploy.Source.asset(フォルダ)` | フォルダの中身（zip） |
| `lambda.Code.fromAsset(フォルダ)` | Lambda のプログラム（zip） |
| `ecs.ContainerImage.fromAsset(フォルダ)` | コンテナイメージ（ECR に送る。この教材では使わない） |

zip の名前は、**中身から計算したハッシュ**（64 文字の英数字）です。中身が 1 文字でも変わると、名前も変わります。

- 中身が同じ → 名前も同じ → **もう一度送らない**
- 中身が変わる → 名前も変わる → テンプレートも変わる → **CloudFormation が「変わった」と気づく**

「Lambda のプログラムを直したのに、変わらない」という事故が起きないのは、この仕組みのおかげです。

## 4. Lambda と API（2 回目）

③ の下に、④⑤⑥ を足します。

```typescript
    // ④ API の本体（Lambda）と、そのログ
    const apiLogs = new logs.LogGroup(this, 'BookApiLogs', {
      retention: logs.RetentionDays.ONE_WEEK,
      removalPolicy: cdk.RemovalPolicy.DESTROY,
    });
    const fn = new lambda.Function(this, 'BookApiFunction', {
      runtime: lambda.Runtime.PYTHON_3_13,
      architecture: lambda.Architecture.ARM_64,
      handler: 'app.handler',
      code: lambda.Code.fromAsset(LAMBDA_DIR),
      memorySize: 256,
      timeout: cdk.Duration.seconds(10),
      logGroup: apiLogs,
      environment: {
        TABLE_NAME: table.tableName,
        COVERS_BUCKET: covers.bucketName,
        STAGE_LABEL: 'practice',
      },
    });

    // ⑤ Lambda に、読むための権限だけを渡す
    table.grants.readData(fn);
    covers.grants.read(fn);

    // ⑥ インターネットからの入り口（HTTP API）
    const api = new apigwv2.HttpApi(this, 'BookHttpApi', { createDefaultStage: false });
    const stage = api.addStage('Stage', {
      stageName: '$default',
      autoDeploy: true,
      throttle: { rateLimit: 10, burstLimit: 20 },
    });
    const integration = new HttpLambdaIntegration('BookApiIntegration', fn);
    for (const routePath of ['/', '/books', '/books/{bookId}', '/recommend']) {
      api.addRoutes({ path: routePath, methods: [apigwv2.HttpMethod.GET], integration });
    }
```

いちばん下に、API の URL の出力を足します。その上のコメントの番号は、② から ⑦ に直しておきましょう（`// ⑦ デプロイの後に画面へ出す値`）。

```typescript
    new cdk.CfnOutput(this, 'ApiUrl', { value: stage.url });
```

### ④ Lambda

| 設定 | 意味 |
|---|---|
| `runtime` | プログラムを動かす環境。Python 3.13 |
| `architecture: ARM_64` | CPU の種類。同じ時間なら x86 より料金が安い |
| `handler: 'app.handler'` | 「`app.py` の中の `handler` 関数を呼ぶ」。**ファイル名.関数名** |
| `code: Code.fromAsset(…)` | プログラムのフォルダ。アセットになる |
| `memorySize`・`timeout` | メモリ（MB）と、止めるまでの時間 |
| `logGroup` | ログの置き場所。1 週間で消えるようにした |
| `environment` | プログラムに渡す値（環境変数） |

`TABLE_NAME: table.tableName` は、03 章で見た **トークン** です。表の名前はまだ決まっていませんが、CloudFormation が、表を作った後に本物の名前を入れてくれます。同時に「**表を先に作り、Lambda は後**」という順番も、自動で決まります。

> [!TIP]
> `STAGE_LABEL` などのテンプレートに入る文字は、**半角の英数字** にしておくのがおすすめです。説明文などに日本語を入れると、CloudFormation の画面や `cdk diff` で `?` に化けて見えることがあります。日本語は、`app.py` のようなプログラムの側に書きます。

### ⑤ 権限：grants

Lambda は、はじめは何の権限も持っていません（ログを書く権限だけ、CDK が付けます）。`table.grants.readData(fn)` は、「`fn` に、この表の **データを読む** 権限を渡す」という意味です。テンプレートの中には、次のようなポリシーができます。

```json
{
  "Action": [
    "dynamodb:BatchGetItem", "dynamodb:Query", "dynamodb:GetItem",
    "dynamodb:Scan", "dynamodb:ConditionCheckItem", "dynamodb:DescribeTable"
  ],
  "Effect": "Allow",
  "Resource": [{ "Fn::GetAtt": ["Books8C439C90", "Arn"] }]
}
```

操作は読むものだけ、相手はこの表だけ。**最小権限** に近いものが、1 行でできました。

| 書き方 | 渡す権限 |
|---|---|
| `table.grants.readData(fn)` | 読むだけ |
| `table.grants.writeData(fn)` | 書くだけ |
| `table.grants.readWriteData(fn)` | 読み書き |
| `table.grants.actions(fn, 'dynamodb:GetItem')` | **書いた操作だけ**。いちばん細かく絞れる |
| `bucket.grants.read(fn)` | バケットの一覧と、中身を読む |

> [!NOTE]
> ほかの教材や、インターネットの記事では、`table.grantReadData(fn)`・`bucket.grantRead(fn)` という **古い書き方** をよく見ます。いまも動き、意味は同じです。執筆時点では、`grants.〇〇()` の形がすすめられています。

### ⑥ HTTP API

- `createDefaultStage: false` にして、**ステージ**（公開する場所）を自分で作っています。`throttle`（受け付ける数の制限）を付けるためです。
- `rateLimit: 10` は 1 秒あたり 10 回、`burstLimit: 20` は瞬間的に受け付ける数の目安です。だれでも呼べる API なので、**たくさん呼ばれても料金が増えすぎない** ようにします。
- `for (const routePath of […])` で、4 つの **ルート**（URL の道すじ）を作っています。くり返しをプログラムで書けるのが、CDK の良いところです。

> [!WARNING]
> この API には **認証がありません**。URL を知っている人は、だれでも見られます。公開してよい本の情報を **読むだけ** なので、このようにしています。書き込みや、個人の情報を扱う API では、必ず認証を付けます（[Web アプリにログインを付ける教材](../../serverless-auth-app/README.md) で扱います）。

差分を見て、デプロイします。

```bash
npx cdk diff
npx cdk deploy
```

diff には、`[+]` がたくさん並びます。HTTP API のルート 1 つごとに、**API が Lambda を呼んでよいという許可**（`AWS::Lambda::Permission`）も、自動で作られています。

最後の `Outputs` に、`MikazukiBooks.ApiUrl` が出ます。

## 5. 本を入れて、ページを開く

表は、まだ空です。`work` フォルダから、次を実行します（02 章の仮想環境を有効にしておきます）。

```bash
python ../tools/books.py put --stack MikazukiBooks
python ../tools/books.py list --stack MikazukiBooks
```

```text
表: MikazukiBooks-Books8C439C90-…
  cat-street     猫と歩く商店街（小田まひろ）1430 円
  moon-cafe      月の裏側の喫茶店（青野みなと）1650 円
  …
合計 6 冊
```

`ApiUrl` の URL を、ブラウザで開いてください。みかづき書店のページに、6 冊の本と表紙が並べば成功です。URL の後ろに、次の道を足しても試せます。

| 道 | 返ってくるもの |
|---|---|
| `/` | ページ（HTML） |
| `/books` | 全部の本（JSON） |
| `/books/moon-cafe` | 1 冊だけ |
| `/books/nothing` | 「見つかりませんでした」（404） |
| `/recommend` | どれか 1 冊。読み込み直すたびに変わる |

> [!NOTE]
> 表紙のバケットは非公開です。それでも画像が見えるのは、Lambda が **署名付き URL**（5 分だけ使える、特別な URL）を作って、ページに入れているからです。5 分たつと画像の URL は使えなくなりますが、ページを読み込み直せば、新しい URL になります。

## 6. プログラムだけを変えてみる

`work/lambda/book_api/app.py` の `MESSAGE` を、好きなことばに変えます。

```python
MESSAGE = "今夜のおともに、とっておきの 1 冊を。"
```

差分を見ます。

```bash
npx cdk diff
```

```text
[~] AWS::Lambda::Function MikazukiBooks/BookApiFunction BookApiFunction816C1005
 ├─ [~] Code
 │   └─ [~] .S3Key:
 │       ├─ [-] bc86c085b4bb….zip
 │       └─ [+] fae7a16f4316….zip
 └─ [~] Metadata …
```

（ハッシュは途中を省いています。あなたの画面では、別の文字になります。）変わったのは、**アセットの名前だけ** です。`[~]` だけで `replace` はないので、同じ Lambda の中身だけが入れ替わります。`npx cdk deploy` して、ページを読み込み直してください。

> [!NOTE]
> **プログラムの変更も、構成の変更も、同じ `cdk deploy` で送れます**。「どの版のプログラムと、どの版の構成が組になっているか」がずれません。

## 7. 見本と見比べる

全体は、次のようになります。

<details>
<summary>完成した lib/books-stack.ts を開く</summary>

```typescript
import * as path from 'path';
import * as cdk from 'aws-cdk-lib';
import * as apigwv2 from 'aws-cdk-lib/aws-apigatewayv2';
import { HttpLambdaIntegration } from 'aws-cdk-lib/aws-apigatewayv2-integrations';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as s3 from 'aws-cdk-lib/aws-s3';
import * as s3deploy from 'aws-cdk-lib/aws-s3-deployment';
import { Construct } from 'constructs';

// アセット（一緒に送るファイル）の場所
const LAMBDA_DIR = path.join(__dirname, '../lambda/book_api');
const COVERS_DIR = path.join(__dirname, '../assets/covers');

export class BooksStack extends cdk.Stack {
  constructor(scope: Construct, id: string, props?: cdk.StackProps) {
    super(scope, id, props);

    // ① 本の表紙を入れるバケット（非公開）
    const covers = new s3.Bucket(this, 'Covers', {
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      enforceSSL: true,
      removalPolicy: cdk.RemovalPolicy.DESTROY,
      autoDeleteObjects: true,
    });

    // ② 本のデータを入れる表
    const table = new dynamodb.TableV2(this, 'Books', {
      partitionKey: { name: 'bookId', type: dynamodb.AttributeType.STRING },
      billing: dynamodb.Billing.onDemand(),
      removalPolicy: cdk.RemovalPolicy.DESTROY,
    });

    // ③ 手元の表紙の画像を、デプロイのたびにバケットへ送る
    new s3deploy.BucketDeployment(this, 'UploadCovers', {
      sources: [s3deploy.Source.asset(COVERS_DIR)],
      destinationBucket: covers,
      logGroup: new logs.LogGroup(this, 'UploadCoversLogs', {
        retention: logs.RetentionDays.ONE_WEEK,
        removalPolicy: cdk.RemovalPolicy.DESTROY,
      }),
    });

    // ④ API の本体（Lambda）と、そのログ
    const apiLogs = new logs.LogGroup(this, 'BookApiLogs', {
      retention: logs.RetentionDays.ONE_WEEK,
      removalPolicy: cdk.RemovalPolicy.DESTROY,
    });
    const fn = new lambda.Function(this, 'BookApiFunction', {
      runtime: lambda.Runtime.PYTHON_3_13,
      architecture: lambda.Architecture.ARM_64,
      handler: 'app.handler',
      code: lambda.Code.fromAsset(LAMBDA_DIR),
      memorySize: 256,
      timeout: cdk.Duration.seconds(10),
      logGroup: apiLogs,
      environment: {
        TABLE_NAME: table.tableName,
        COVERS_BUCKET: covers.bucketName,
        STAGE_LABEL: 'practice',
      },
    });

    // ⑤ Lambda に、読むための権限だけを渡す
    table.grants.readData(fn);
    covers.grants.read(fn);

    // ⑥ インターネットからの入り口（HTTP API）
    const api = new apigwv2.HttpApi(this, 'BookHttpApi', { createDefaultStage: false });
    const stage = api.addStage('Stage', {
      stageName: '$default',
      autoDeploy: true,
      throttle: { rateLimit: 10, burstLimit: 20 },
    });
    const integration = new HttpLambdaIntegration('BookApiIntegration', fn);
    for (const routePath of ['/', '/books', '/books/{bookId}', '/recommend']) {
      api.addRoutes({ path: routePath, methods: [apigwv2.HttpMethod.GET], integration });
    }

    // ⑦ デプロイの後に画面へ出す値
    new cdk.CfnOutput(this, 'CoversBucketName', { value: covers.bucketName });
    new cdk.CfnOutput(this, 'BooksTableName', { value: table.tableName });
    new cdk.CfnOutput(this, 'ApiUrl', { value: stage.url });
  }
}
```

</details>

`steps/04-api/` の見本は、`LAMBDA_DIR` と `COVERS_DIR` の 2 行だけが違います。同じファイルを何度も置かないように、`infra/` の中の `lambda/` と `assets/` を指しているためです。中身は同じです。

> [!TIP]
> どうしても直せないときは、`steps/04-api/` で `npx cdk deploy` を実行すれば、先に進めます。スタックの名前も論理 ID も同じなので、**あなたのスタックが、見本の形に更新** されます。その後、上のコードを `work/` に写しておきましょう。

---

## ✅ チェックリスト

- [ ] S3 のバケットに、表紙の画像が 6 つ入っている
- [ ] 表に 6 冊の本が入り、ブラウザでページが開けた
- [ ] コンソールの **IAM** か、`cdk diff` の表で、Lambda の権限が **読むだけ** なのを確かめた
- [ ] `MESSAGE` を変えて、diff でアセットの名前だけが変わるのを見た

## 💡 考えてみよう

- `table.grants.readData(fn)` の行を消して、デプロイしたとします。デプロイは成功するでしょうか。ページはどうなるでしょうか。
- `BucketDeployment` と `Code.fromAsset` は、どちらも bootstrap のバケットを使います。最後にファイルが置かれる場所は、どう違うでしょうか。

<details>
<summary>解答例</summary>

- **デプロイは成功します**。CloudFormation は「この Lambda に、この権限が必要だ」とは知らないからです。ページを開くと、Lambda が DynamoDB に断られ（`AccessDeniedException`）、500 のエラーになります。06 章で、こういう間違いをテストで見つける方法を学びます。
- `Code.fromAsset` の zip は、bootstrap のバケットから **Lambda** に読み込まれます。`BucketDeployment` は、bootstrap のバケットの zip を取り出して、**自分で作ったバケット**（`Covers`）にファイルとして並べます。

</details>

## 📝 SAA 試験のポイント

- **Lambda の権限は 2 種類**：Lambda が何をできるかは **実行ロール**、だれが Lambda を呼べるかは **リソースベースのポリシー**。
- 非公開の S3 の中身を、期限つきで見せるには **署名付き URL**。
- **DynamoDB オンデマンド** は、アクセス数が読めないときに向く。使った分だけの課金。
- **API Gateway のスロットリング** で、使いすぎや急な増加から後ろのサービスを守る。
- **HTTP API** は REST API より安く、機能はしぼられている。

[← 03 最初のスタック](03-first-stack.md) ｜ [目次](../README.md) ｜ [次へ：05 安全な更新 →](05-safe-updates.md)
