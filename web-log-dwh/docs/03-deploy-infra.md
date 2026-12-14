# 03 インフラを構築しよう (CDK)

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 ログを集める →](04-ingest.md)

## この章のゴール

- CDK のコードを読んで、**どんなリソースが作られるか** を説明できる
- コマンド 1 つで、すべてのリソースをデプロイできる

> [!IMPORTANT]
> **デプロイには 10〜15 分かかります**（ほとんどが Redshift Serverless の作成時間です）。先に「4. デプロイ」のコマンドを実行してから、待っている間にコードを読むのがおすすめです。

---

## 1. コードの構成

| ファイル | 役割 |
|---|---|
| `infra/bin/app.ts` | エントリーポイント。スタック `WebLogDwhStack` を 1 つ作る |
| `infra/lib/web-log-dwh-stack.ts` | リソースの定義本体 |
| `sql/athena/*.sql` | Athena の「保存済みクエリ」として登録される SQL（⑥ で読み込む） |
| `lambda/site/app.py` | 自作サイトの Lambda のコード（⑦） |

`web-log-dwh-stack.ts` をエディタで開き、次の説明と見比べてください。コメントの番号と対応しています。

## 2. コードを読んでみよう

### ログの列の定義 `LOG_COLUMNS`

ファイルの先頭に、アクセスログ 1 行の **列の名前と型** が並んでいます。

```ts
export const LOG_COLUMNS = [
  { name: 'ts', type: 'string', comment: 'アクセス日時（日本時間）例: 2026-12-01 21:15:03' },
  { name: 'visitor_id', type: 'string', ... },
  ...
  { name: 'status', type: 'int', comment: 'HTTP ステータスコード' },
  ...
];
```

この定義は、② の Glue のテーブル（Firehose が Parquet に変換するときの設計図）で使います。Parquet は **列ごとに型を持つ** 形式なので、変換する前に「どの列が文字列で、どの列が数値か」を決めておく必要があるのです。

### ① S3 バケット（データレイクと Athena の結果）

```ts
const dataBucket = new s3.Bucket(this, 'DataBucket', {
  bucketName: `${project}-data-${Aws.ACCOUNT_ID}`,
  blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
  enforceSSL: true,
  lifecycleRules: [{ prefix: 'errors/', expiration: Duration.days(7) }],
  removalPolicy: RemovalPolicy.DESTROY,
  autoDeleteObjects: true,
});
```

- **データレイク本体** のバケットです。名前は `weblog-dwh-data-<アカウントID>` になります（S3 のバケット名は世界中で重複できないため、アカウント ID を付けています）。
- `blockPublicAccess` と `enforceSSL` で、**インターネットに公開しない・暗号化された通信だけを許可する** 設定にしています。
- `autoDeleteObjects: true`：`cdk destroy` のときに、**中のファイルごと** バケットを削除します（通常、ファイルが残っているバケットは削除できません）。学習用の設定です。
- もう 1 つの `AthenaResultsBucket` は、**Athena のクエリ結果** の保存先です。結果は 7 日で自動的に消えるようにしています。

### ② Glue のデータベースとスキーマ用テーブル

```ts
const database = new glue.CfnDatabase(this, 'Database', {
  catalogId: Aws.ACCOUNT_ID,
  databaseInput: { name: 'weblog_db', ... },
});
const schemaTable = new glue.CfnTable(this, 'FirehoseSchemaTable', {
  ...
  tableInput: {
    name: 'firehose_schema',
    storageDescriptor: { columns: LOG_COLUMNS.map(...), ... },
  },
});
```

- **Glue Data Catalog** に、データベース `weblog_db` を作ります。Athena や Redshift Spectrum からは、この名前でテーブルを探します。
- `firehose_schema` は、Firehose が JSON を Parquet に変換するときに参照する **設計図だけのテーブル** です。データは入っていないので、分析には使いません。分析用のテーブルは、05 章で Crawler が作ります。

### ③ Firehose（Parquet 用）

```ts
const extractDt = firehose.MetadataExtractionProcessor.jq16({ dt: '.ts[0:10]' });

const parquetStream = new firehose.DeliveryStream(this, 'ParquetStream', {
  deliveryStreamName: 'weblog-dwh-parquet',
  destination: new firehose.S3Bucket(dataBucket, {
    dataOutputPrefix: 'parquet/dt=!{partitionKeyFromQuery:dt}/',
    errorOutputPrefix: 'errors/parquet/!{firehose:error-output-type}/!{timestamp:yyyy-MM-dd}/',
    bufferingSize: Size.mebibytes(64),
    bufferingInterval: Duration.seconds(60),
    dynamicPartitioning: { enabled: true },
    processors: [extractDt],
    dataFormatConversion: {
      schemaConfiguration: firehose.SchemaConfiguration.fromCfnTable(schemaTable, { region: Aws.REGION }),
      inputFormat: firehose.InputFormat.OPENX_JSON,
      outputFormat: new firehose.ParquetOutputFormat({ compression: firehose.ParquetCompression.SNAPPY }),
    },
    ...
  }),
});
```

ここがこの教材の「心臓部」です。詳しくは 04 章で説明しますが、ポイントは 3 つです。

| 設定 | 意味 |
|---|---|
| `bufferingSize` / `bufferingInterval` | **64 MiB たまるか、60 秒たったら** ファイルにして S3 に書き出す |
| `dynamicPartitioning` + `extractDt` | ログの `ts`（`2026-12-05 20:14:03`）の **先頭 10 文字 = 日付** を取り出し、`dt=2026-12-05/` のフォルダに振り分ける（**動的パーティショニング**） |
| `dataFormatConversion` | JSON を、② の設計図に従って **Parquet（Snappy 圧縮）** に変換する |

`.ts[0:10]` は **jq** という JSON 処理の言語で書いた式で、「`ts` の 0 文字目から 10 文字目の手前まで」という意味です。

### ④ Firehose（JSON 用）

```ts
const jsonStream = new firehose.DeliveryStream(this, 'JsonStream', {
  deliveryStreamName: 'weblog-dwh-json',
  destination: new firehose.S3Bucket(dataBucket, {
    dataOutputPrefix: 'json/dt=!{partitionKeyFromQuery:dt}/',
    ...
    processors: [extractDt, new firehose.AppendDelimiterToRecordProcessor()],
    compression: firehose.Compression.UNCOMPRESSED,
  }),
});
```

06 章で **JSON と Parquet を比べる** ための Firehose です。形式の変換はせず、受け取った JSON を **そのまま** 保存します。`AppendDelimiterToRecordProcessor` は、レコードの間に **改行** を入れる処理です（入れないと、JSON が 1 行にくっついてしまい、Athena で読めません）。

> [!NOTE]
> 本番では、比較のためだけに同じデータを 2 か所に保存することはありません。この教材では、**同じデータを 2 つの形式で比べる** ために、あえて 2 本の Firehose に送っています。

### ⑤ Glue Crawler

```ts
const crawler = new glue.CfnCrawler(this, 'Crawler', {
  name: 'weblog-dwh-crawler',
  role: crawlerRole.roleArn,
  databaseName: 'weblog_db',
  tablePrefix: 'access_logs_',
  targets: {
    s3Targets: [{ path: `s3://${dataBucket.bucketName}/parquet/` }, { path: `s3://${dataBucket.bucketName}/json/` }],
  },
  ...
});
```

- `parquet/` と `json/` の 2 つのフォルダを調べて、**テーブル `access_logs_parquet` と `access_logs_json`** を作ります（`tablePrefix` + フォルダ名）。
- **スケジュールは設定していません**。05 章で、自分で 1 回だけ実行します。
- Crawler の IAM ロールには、AWS 管理ポリシー `AWSGlueServiceRole` と、データのバケットを **読む権限だけ** を付けています。

### ⑥ Athena のワークグループと保存済みクエリ

```ts
const workGroup = new athena.CfnWorkGroup(this, 'WorkGroup', {
  name: 'weblog-dwh-wg',
  recursiveDeleteOption: true,
  workGroupConfiguration: {
    enforceWorkGroupConfiguration: true,
    bytesScannedCutoffPerQuery: 1024 * 1024 * 1024,
    engineVersion: { selectedEngineVersion: 'Athena engine version 3' },
    resultConfiguration: { outputLocation: `s3://${resultsBucket.bucketName}/results/` },
  },
});
```

- **ワークグループ** は、Athena の利用者やチームごとの「作業部屋」です。結果の保存先や、使える量の上限を部屋ごとに決められます。
- `bytesScannedCutoffPerQuery`：**1 クエリで 1 GB を超えてスキャンしたら、自動で止める** 設定です。うっかり大量のデータをスキャンして料金がかさむのを防ぎます。
- `enforceWorkGroupConfiguration`：利用者がクエリごとに結果の保存先などを変えられないようにします。

続く `for` 文では、`sql/athena/` フォルダの `.sql` ファイルを読み込み、**保存済みクエリ (Saved queries)** として登録しています。Athena のコンソールから、クリック 1 つで呼び出せます。

### ⑦ 自作サイト（API Gateway + Lambda）

```ts
const siteFunction = new lambda.Function(this, 'SiteFunction', {
  functionName: 'weblog-dwh-site',
  ...
  environment: { PARQUET_STREAM: ..., JSON_STREAM: ... },
});
parquetStream.grantPutRecords(siteFunction);
jsonStream.grantPutRecords(siteFunction);

const siteApi = new apigwv2.HttpApi(this, 'SiteApi', {
  defaultIntegration: new HttpLambdaIntegration('SiteIntegration', siteFunction),
});
```

- どの URL にアクセスしても、この Lambda が呼ばれます（`defaultIntegration`）。Lambda は URL に応じたページを返し、**そのアクセスのログを 2 本の Firehose に送ります**。
- `grantPutRecords`：Firehose に **書き込む権限だけ** を付けています。

> [!WARNING]
> このサイトは **学習用のため認証がありません**。URL を知っていれば誰でもアクセスでき、そのたびにログが増えます。URL を公開しないでください。本番では、CloudFront + WAF でアクセスを制限したり、Web サーバーやロードバランサーの標準のアクセスログ機能を使ったりします。

### ⑧ Redshift Serverless

Redshift Serverless は、5 つの部品でできています。

| # | 部品 | 役割 |
|---|---|---|
| ⑧-1 | **VPC**（3 つの AZ のプライベートサブネット） | Redshift を置くネットワーク。NAT ゲートウェイは作らないので、**時間課金はありません** |
| ⑧-2 | **IAM ロール** `weblog-dwh-redshift-role` | Redshift が S3（COPY）と Glue Data Catalog（Spectrum）を **読む** ための権限 |
| ⑧-3 | **Secrets Manager** `weblog-dwh/redshift-admin` | 管理者ユーザー `admin` のパスワードを自動生成して保管 |
| ⑧-4 | **名前空間 (Namespace)** `weblog-dwh` | データベース・ユーザー・テーブルなど「データの入れ物」 |
| ⑧-5 | **ワークグループ (Workgroup)** `weblog-dwh` | クエリを実行する「計算資源」。**ベース容量は最小の 4 RPU** |

```ts
const namespace = new redshiftserverless.CfnNamespace(this, 'Namespace', {
  namespaceName: 'weblog-dwh',
  adminUsername: 'admin',
  adminUserPassword: adminSecret.secretValueFromJson('password').unsafeUnwrap(),
  iamRoles: [redshiftRole.roleArn],
  defaultIamRoleArn: redshiftRole.roleArn,
});
const redshiftWorkgroup = new redshiftserverless.CfnWorkgroup(this, 'Workgroup', {
  workgroupName: 'weblog-dwh',
  namespaceName: 'weblog-dwh',
  baseCapacity: 4,
  publiclyAccessible: false,
  subnetIds: vpc.isolatedSubnets.map((s) => s.subnetId),
  ...
});
```

- **RPU (Redshift Processing Unit)** は、Redshift Serverless の計算能力の単位です。1 RPU あたり 16 GB のメモリが使えます。ベース容量は、クエリを実行するときに **最初に用意される RPU の数** で、負荷が高いと自動で増えます。
- `defaultIamRoleArn`：SQL の中で `IAM_ROLE default` と書くだけで、⑧-2 のロールを使えるようにしています。
- `unsafeUnwrap()` という名前は物騒ですが、ここでは CloudFormation の **動的参照**（`{{resolve:secretsmanager:…}}`）に変換されるだけで、パスワードそのものはテンプレートに書かれません。
- `publiclyAccessible: false`：インターネットからは接続できません。07 章では、AWS のコンソールの **クエリエディタ v2** から接続します。

> [!NOTE]
> Redshift Serverless のベース容量の最小値は、以前は 8 RPU でしたが、2025 年に東京リージョンなどで **4 RPU** が選べるようになりました。小さなデータの学習には十分です。

### ⑨ 出力 (Outputs)

デプロイ後に使う値（バケット名、サイトの URL など）を表示します。

## 3. デプロイ前の確認

```bash
cd infra
npx cdk diff
```

緑色の `[+]` が「これから作られるリソース」です。IAM の権限が変わる場合は、表で確認が求められます。

## 4. デプロイ

```bash
npx cdk deploy
```

- `Do you wish to deploy these changes (y/n)?` と聞かれたら `y` を入力します。
- **完了まで 10〜15 分** ほどかかります。ターミナルはそのままにして、待ちましょう。

成功すると、最後にこのような **Outputs** が表示されます。

```text
 ✅  WebLogDwhStack

Outputs:
WebLogDwhStack.AthenaResultsBucketName = weblog-dwh-athena-results-123456789012
WebLogDwhStack.AthenaWorkGroup = weblog-dwh-wg
WebLogDwhStack.CrawlerName = weblog-dwh-crawler
WebLogDwhStack.DataBucketName = weblog-dwh-data-123456789012
WebLogDwhStack.JsonStreamName = weblog-dwh-json
WebLogDwhStack.ParquetStreamName = weblog-dwh-parquet
WebLogDwhStack.RedshiftAdminSecretName = weblog-dwh/redshift-admin
WebLogDwhStack.RedshiftRoleArn = arn:aws:iam::123456789012:role/weblog-dwh-redshift-role
WebLogDwhStack.RedshiftWorkgroupName = weblog-dwh
WebLogDwhStack.SiteUrl = https://abcde12345.execute-api.ap-northeast-1.amazonaws.com/
```

**`DataBucketName` と `SiteUrl` は後の章で使う** ので、メモしておきましょう。

> [!NOTE]
> Outputs を見失った場合は、次のコマンドで再表示できます。
> ```bash
> aws cloudformation describe-stacks --stack-name WebLogDwhStack --query "Stacks[0].Outputs" --output table
> ```

## 5. コンソールで確認してみよう

リージョンが **東京** になっていることを確認してから、次のリソースを確認しましょう。

| コンソール | 確認するもの |
|---|---|
| CloudFormation | スタック `WebLogDwhStack` が `CREATE_COMPLETE` |
| Amazon Data Firehose | `weblog-dwh-parquet`、`weblog-dwh-json`（ステータス：**アクティブ**） |
| S3 | `weblog-dwh-data-…`、`weblog-dwh-athena-results-…`（まだ空） |
| AWS Glue → Data Catalog → データベース | `weblog_db`（テーブルは `firehose_schema` だけ） |
| AWS Glue → Data Catalog → クローラー | `weblog-dwh-crawler`（状態：**Ready**） |
| Amazon Athena → ワークグループ | `weblog-dwh-wg` |
| Amazon Redshift → Redshift Serverless | 名前空間 `weblog-dwh`、ワークグループ `weblog-dwh`（ステータス：**Available**） |
| Lambda → 関数 | `weblog-dwh-site` |

---

## ✅ チェックリスト

- [ ] `npx cdk deploy` が成功し、Outputs が表示された
- [ ] `DataBucketName` と `SiteUrl` をメモした
- [ ] Redshift Serverless のワークグループが **Available** になっていることを確認した

## 💡 考えてみよう

- Athena のワークグループに `bytesScannedCutoffPerQuery`（スキャン量の上限）を設定しないと、どんな事故が起こりうるでしょうか？
- Firehose の変換用のスキーマ（② の `firehose_schema`）と、実際に送るログの列名がずれていたら、どうなると思いますか？

<details>
<summary>解答例</summary>

- 何 TB もあるテーブルに条件なしで `SELECT *` を実行すると、そのクエリ 1 回で大きな料金がかかります。上限があれば、途中で自動的に止まります。
- スキーマにない列は Parquet に書かれず、**黙って捨てられます**。逆に、スキーマにあってログにない列は `null` になります。列名を変えるときは、送る側とスキーマの両方を直す必要があります（形式変換に失敗したレコードは `errors/` フォルダに保存されます）。

</details>

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 ログを集める →](04-ingest.md)
