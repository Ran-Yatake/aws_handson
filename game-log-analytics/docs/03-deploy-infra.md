# 03 インフラを構築しよう (CDK)

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 プレイログを流す →](04-stream-logs.md)

## この章のゴール

- CDK のコードを読んで、**どんなリソースが作られるか** を説明できる
- コマンド 1 つで、すべてのリソースをデプロイできる

> [!IMPORTANT]
> **デプロイには 10〜20 分ほどかかります**（ほとんどが Redshift Serverless の作成時間です）。先に「4. デプロイ」のコマンドを実行してから、待っている間にコードを読むのがおすすめです。
> デプロイの前に、02 章の **Flink のコネクタ（JAR）のダウンロード** が終わっていることを確認してください。

---

## 1. コードの構成

| ファイル | 役割 |
|---|---|
| `infra/bin/app.ts` | エントリーポイント。`cdk.json` の設定を読んで、スタックを 1 つ作る |
| `infra/lib/game-log-analytics-stack.ts` | リソースの定義本体 |
| `infra/cdk.json` | Redshift Serverless を置く AZ と、容量（RPU）の設定 |

`game-log-analytics-stack.ts` をエディタで開き、次の説明と見比べてください。コメントの番号（①〜⑨）と対応しています。

## 2. コードを読んでみよう

### ① S3 バケット（データレイク）

```ts
const lakeBucket = new s3.Bucket(this, 'LakeBucket', {
  bucketName: `${project}-lake-${this.account}`,
  blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
  removalPolicy: RemovalPolicy.DESTROY,
  autoDeleteObjects: true,
});
```

生ログを貯める **データレイク** です。バケット名は世界中で重複できないので、末尾に **アカウント ID** を付けています（例：`game-log-lake-123456789012`）。

- `autoDeleteObjects: true`：`cdk destroy` のときに、中のファイルごとバケットを削除します（学習用）。本番では、大切なログを誤って消さないように `RETAIN` にします。

### ② Kinesis Data Streams（2 本）

```ts
const eventStream = new kinesis.Stream(this, 'EventStream', {
  streamName: `${project}-events`,
  streamMode: kinesis.StreamMode.PROVISIONED,
  shardCount: 1,
  retentionPeriod: Duration.hours(24),
});
```

| ストリーム | 流れるもの | 書く人 → 読む人 |
|---|---|---|
| `game-log-events` | プレイログ | シミュレーター → **Flink と Firehose** |
| `game-log-hot-areas` | 集計結果 | Flink → Lambda |

どちらも 1 シャードです。1 シャードは 1 秒に 1,000 件（1 MB）まで書き込めるので、この教材のシミュレーター（1 秒に十数件）には十分です。

### ③ Amazon Data Firehose

```ts
new firehose.DeliveryStream(this, 'ToS3', {
  deliveryStreamName: `${project}-to-s3`,
  source: new firehose.KinesisStreamSource(eventStream),
  destination: new firehose.S3Bucket(lakeBucket, {
    dataOutputPrefix: 'raw/dt=!{timestamp:yyyy-MM-dd}/',
    errorOutputPrefix: 'errors/!{firehose:error-output-type}/dt=!{timestamp:yyyy-MM-dd}/',
    timeZone: TimeZone.ASIA_TOKYO,
    bufferingInterval: Duration.seconds(60),
    compression: firehose.Compression.UNCOMPRESSED,
    ...
  }),
});
```

- **`source`**：Kinesis の `game-log-events` を読みます（Flink とは別の読み手）。
- **`dataOutputPrefix`**：`raw/dt=2026-12-08/` のように **日付ごとのフォルダ** に保存します。`timeZone` で日付を日本時間にしています。
- **`bufferingInterval`**：60 秒ぶんためてから 1 つのファイルにします。学習用に短くしています。
- **`compression`**：中身を目で確認できるように圧縮しません。本番では GZIP や Parquet（09 章）にして、保存料金と読み込み時間を減らします。

### ④ Managed Service for Apache Flink

```ts
const flinkCode = new s3assets.Asset(this, 'FlinkCode', { path: flinkDir, ... });

const flinkApp = new kda.CfnApplication(this, 'FlinkApp', {
  applicationName: `${project}-flink`,
  runtimeEnvironment: 'FLINK-1_20',
  applicationConfiguration: {
    applicationCodeConfiguration: { codeContentType: 'ZIPFILE', codeContent: { s3ContentLocation: … } },
    environmentProperties: {
      propertyGroups: [
        { propertyGroupId: 'kinesis.analytics.flink.run.options',
          propertyMap: { python: 'main.py', jarfile: `lib/${FLINK_CONNECTOR_JAR}` } },
        { propertyGroupId: 'InputStream0',  propertyMap: { 'stream.arn': …, 'aws.region': …, … } },
        { propertyGroupId: 'OutputStream0', propertyMap: { 'stream.arn': …, 'aws.region': … } },
      ],
    },
    flinkApplicationConfiguration: {
      parallelismConfiguration: { configurationType: 'CUSTOM', parallelism: 1, parallelismPerKpu: 1, autoScalingEnabled: false },
      ...
    },
  },
});
```

- **`s3assets.Asset`**：`flink/` フォルダ（`main.py` と `lib/` の JAR）を **zip にして S3 にアップロード** します。これが Flink アプリのコードになります。
- **`runtimeEnvironment: 'FLINK-1_20'`**：Apache Flink 1.20 で動かします。
- **ランタイムプロパティ**（`environmentProperties`）：アプリに渡す設定です。
  - `kinesis.analytics.flink.run.options`：**PyFlink のアプリであること**（`python: main.py`）と、同梱する JAR の場所を伝えます。
  - `InputStream0` / `OutputStream0`：読み書きするストリームの ARN です。**コードにストリーム名を直接書かず**、ここから受け取ります。
- **並列度 1・自動スケーリングなし**：処理能力を最小の **1 KPU** に固定して、料金を抑えています。
- Flink の L2 コンストラクトは aws-cdk-lib に含まれていない（別の alpha パッケージ）ため、L1 の `CfnApplication` を使っています。

> [!IMPORTANT]
> Flink アプリは **作成されただけでは動きません**（「準備完了 (Ready)」の状態）。料金を抑えるため、**05 章で起動して、05 章の終わりで停止** します。

> [!NOTE]
> Studio ノートブック（ブラウザで Flink SQL を試せる機能）もありますが、実行環境が Apache Flink 1.15 のままなので、この教材ではファイルとして読める **PyFlink のアプリ** にしています。

### ⑤ Lambda + DynamoDB

```ts
const hotAreaTable = new dynamodb.TableV2(this, 'HotAreaTable', {
  tableName: `${project}-hot-areas`,
  partitionKey: { name: 'window_type', type: dynamodb.AttributeType.STRING },
  sortKey: { name: 'window_key', type: dynamodb.AttributeType.STRING },
  timeToLiveAttribute: 'expires_at',
  ...
});
writer.addEventSource(new lambdaEventSources.KinesisEventSource(hotAreaStream, { … }));
```

- Flink の集計結果（`game-log-hot-areas`）を、Lambda (`game-log-hot-area-writer`) が受け取って DynamoDB に保存します。
- **キー**：パーティションキーが `TUMBLE` / `HOP`、ソートキーが `"<ウィンドウの終わり>#<エリア>"` です。時刻順に並ぶので、「最新のウィンドウ」をすぐに取り出せます。
- **TTL**（`expires_at`）：6 時間たった集計結果は DynamoDB が自動で削除します。リアルタイム用なので、古い結果は要りません（過去の分析は Redshift で行います）。

### ⑥ Glue データカタログ（外部テーブル）

```ts
new glue.CfnTable(this, 'RawEventsTable', {
  databaseName: 'game_log_raw',
  tableInput: {
    name: 'raw_events',
    partitionKeys: [{ name: 'dt', type: 'string' }],
    storageDescriptor: {
      location: `s3://${lakeBucket.bucketName}/raw/`,
      serdeInfo: { serializationLibrary: 'org.openx.data.jsonserde.JsonSerDe', … },
      columns: [ { name: 'event_id', type: 'string' }, … ],
    },
  },
});
```

S3 の `raw/` フォルダの JSON ファイルを、**列を持つ「表」として扱うための定義** です。データそのものは S3 にあり、ここには「どこに・どんな形で」置いてあるかだけが登録されます。06 章で Redshift Spectrum から使います。

### ⑦ Redshift Serverless

```ts
const vpc = new ec2.Vpc(this, 'Vpc', {
  availabilityZones: props.availabilityZones,
  natGateways: 0,
  subnetConfiguration: [{ name: 'redshift', subnetType: ec2.SubnetType.PRIVATE_ISOLATED, cidrMask: 24 }],
});
const namespace = new redshiftserverless.CfnNamespace(this, 'Namespace', {
  namespaceName: `${project}-ns`,
  manageAdminPassword: true,
  iamRoles: [redshiftRole.roleArn],
  defaultIamRoleArn: redshiftRole.roleArn,
});
const workgroup = new redshiftserverless.CfnWorkgroup(this, 'Workgroup', {
  workgroupName: `${project}-wg`,
  baseCapacity: props.redshiftBaseCapacity, // 4
  maxCapacity: props.redshiftMaxCapacity,   // 8
  publiclyAccessible: false,
  ...
});
```

- **VPC**：Redshift Serverless は VPC の中に置く必要があり、**3 つの AZ のサブネット** が必要です。インターネットに出ない「隔離されたサブネット」だけにして、時間課金の **NAT ゲートウェイを作らない** ようにしています。
- **名前空間 (Namespace)**：データベースやユーザー、テーブルなど「データ側」のまとまりです。
  - `manageAdminPassword: true`：管理者 `admin` のパスワードを Redshift が自動で作り、**Secrets Manager** に保存します。コードにパスワードを書きません。
  - `defaultIamRoleArn`：SQL で `IAM_ROLE default` と書くと、このロールで S3 と Glue を読みます。
- **ワークグループ (Workgroup)**：クエリを処理する「計算側」のまとまりです。
  - **`baseCapacity: 4`**：ベース容量を **現在の最小値の 4 RPU** にしています（RPU = 処理能力の単位）。
  - **`maxCapacity: 8`**：重いクエリでも 8 RPU までしか増えないようにして、使いすぎを防ぎます。

> [!WARNING]
> Redshift Serverless は、**クエリを実行している時間 × RPU** で課金されます（何もしていない間は RPU の料金はかかりません）。1 回のクエリにも最低課金時間があるので、意味のないクエリを繰り返し実行しないようにしましょう。

### ⑧ Quick Sight 用の準備（任意）

07 章で Quick Sight を使う人のために、Quick Sight が VPC の中の Redshift に接続するための **セキュリティグループ** と **IAM ロール** を作っておきます。これ自体に料金はかかりません。

> [!WARNING]
> Quick Sight の VPC 接続用ロールは、ネットワークインターフェイスを作るために `resources: ['*']` になっています（学習用）。本番では、VPC やサブネットを条件で絞ります。

### ⑨ 出力 (Outputs)

デプロイ後に使う値（S3 バケット名、ワークグループ名など）を表示します。

## 3. デプロイ前の確認

```bash
cd infra
npx cdk diff
```

緑色の `[+]` が「これから作られるリソース」です。`AWS::KinesisAnalyticsV2::Application`（Flink）や `AWS::RedshiftServerless::Workgroup` があることを確認しましょう。

> [!NOTE]
> `flink/lib/… がありません` という警告が表示された場合は、02 章の「8. Flink の Kinesis コネクタをダウンロードする」を実行してから、もう一度 `cdk diff` を実行してください。

## 4. デプロイ

```bash
npx cdk deploy
```

- IAM ロールやセキュリティグループの変更について `Do you wish to deploy these changes (y/n)?` と聞かれたら `y` を入力します。
- Flink のコード（JAR を含む zip）のアップロードに少し時間がかかります。
- **完了まで 10〜20 分** ほどかかります。ターミナルはそのままにして、待ちましょう。

成功すると、最後にこのような **Outputs** が表示されます。

```text
 ✅  GameLogAnalyticsStack

Outputs:
GameLogAnalyticsStack.EventStreamName = game-log-events
GameLogAnalyticsStack.FlinkApplicationName = game-log-flink
GameLogAnalyticsStack.HotAreaTableName = game-log-hot-areas
GameLogAnalyticsStack.LakeBucketName = game-log-lake-123456789012
GameLogAnalyticsStack.QuickSightSecurityGroupId = sg-0abc…
GameLogAnalyticsStack.QuickSightSubnetIds = subnet-0aaa…,subnet-0bbb…,subnet-0ccc…
GameLogAnalyticsStack.QuickSightVpcRoleArn = arn:aws:iam::123456789012:role/game-log-quicksight-vpc-role
GameLogAnalyticsStack.RedshiftRoleArn = arn:aws:iam::123456789012:role/game-log-redshift-role
GameLogAnalyticsStack.RedshiftWorkgroupName = game-log-wg
```

**`LakeBucketName` は後の章で何度も使う** ので、メモしておきましょう。

> [!NOTE]
> Outputs を見失った場合は、次のコマンドで再表示できます。
> ```bash
> aws cloudformation describe-stacks --stack-name GameLogAnalyticsStack --query "Stacks[0].Outputs" --output table
> ```

## 5. コンソールで確認してみよう

リージョンが **東京** になっていることを確認してから、次のリソースを確認しましょう。

| コンソール | 確認するもの |
|---|---|
| CloudFormation | スタック `GameLogAnalyticsStack` が `CREATE_COMPLETE` |
| Kinesis → データストリーム | `game-log-events`、`game-log-hot-areas` |
| Amazon Data Firehose | `game-log-to-s3`（ソースが `game-log-events`） |
| Managed Apache Flink → アプリケーション | `game-log-flink`（ステータスが **準備完了 (Ready)**） |
| Lambda → 関数 | `game-log-hot-area-writer` |
| DynamoDB → テーブル | `game-log-hot-areas` |
| S3 | `game-log-lake-<アカウント ID>`（まだ空） |
| AWS Glue → データカタログ → テーブル | `game_log_raw` データベースの `raw_events` |
| Amazon Redshift → サーバーレスダッシュボード | ワークグループ `game-log-wg`、名前空間 `game-log-ns`（ステータスが **利用可能 (Available)**） |

---

## ✅ チェックリスト

- [ ] `npx cdk deploy` が成功し、Outputs が表示された
- [ ] `LakeBucketName` をメモした
- [ ] Flink アプリ `game-log-flink` が **準備完了 (Ready)** になっている（まだ起動しない）
- [ ] Redshift のワークグループ `game-log-wg` が **利用可能** になっている

## 💡 考えてみよう

- Flink アプリのストリームの ARN を `main.py` に直接書かずに「ランタイムプロパティ」で渡しているのは、なぜでしょうか？
- Redshift Serverless の VPC に NAT ゲートウェイを作っていません。それでも S3 のファイルを COPY できるのはなぜでしょうか？（ヒント：`enhancedVpcRouting: false`）
- Redshift Serverless のベース容量を 4 RPU から 32 RPU に上げると、何が良くなり、何が悪くなるでしょうか？

<details>
<summary>解答例</summary>

- 同じコードを、別のストリーム（開発用と本番用など）で使い回せるからです。設定を変えるだけで、コードを変更・再ビルドせずに済みます。
- 拡張 VPC ルーティングを無効にしているので、COPY や Spectrum の S3 へのアクセスは、自分の VPC を通らずに Redshift のサービス側のネットワークを通ります。本番でネットワークを厳しく管理したい場合は、拡張 VPC ルーティングを有効にして、S3 の VPC エンドポイントなどを用意します。
- 重いクエリが速く終わるようになりますが、1 秒あたりの料金が高くなります。データ量が少ないうちは 4 RPU で十分なことが多く、必要になってから上げるのが基本です。

</details>

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 プレイログを流す →](04-stream-logs.md)
