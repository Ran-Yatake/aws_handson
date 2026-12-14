# 03 インフラを構築しよう (CDK)

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 データを流す →](04-ticker.md)

## この章のゴール

- CDK のコードを読んで、**どんなリソースが作られるか** を説明できる
- **PyFlink のアプリが、どうやって AWS に届けられるのか** を説明できる
- コマンド 1 つで、すべてのリソースをデプロイできる

---

## 1. コードの構成

| ファイル | 役割 |
|---|---|
| `infra/bin/app.ts` | エントリーポイント。コネクタの JAR があるか確認し、`cdk.json` の設定を読んでスタックを 1 つ作る |
| `infra/lib/market-dashboard-stack.ts` | リソースの定義本体 |
| `infra/cdk.json` | 設定値（急変のしきい値 3%、移動平均のウィンドウ 20 秒・2 秒ごと） |

`market-dashboard-stack.ts` をエディタで開き、次の説明と見比べてください。コメントの番号と対応しています。

## 2. コードを読んでみよう

### ① Kinesis Data Streams（2 本）

```ts
const ticksStream = new kinesis.Stream(this, 'TicksStream', {
  streamName: 'market-dashboard-ticks',
  streamMode: kinesis.StreamMode.PROVISIONED,
  shardCount: 1,
  retentionPeriod: Duration.hours(24),
});
```

入力用の `market-dashboard-ticks` と、Flink の出力用の `market-dashboard-signals` を、同じ設定で 2 本作ります。どちらも 1 シャード、保持期間 24 時間です。

> [!WARNING]
> シャードは **存在するだけで時間課金** されます。2 本あるので、Flink を止めていても料金はかかり続けます。

### ② DynamoDB（2 つのテーブル）

```ts
const alertsTable = new dynamodb.TableV2(this, 'AlertsTable', {
  tableName: 'market-dashboard-alerts',
  partitionKey: { name: 'day', type: dynamodb.AttributeType.STRING },
  sortKey: { name: 'sk', type: dynamodb.AttributeType.STRING },
  billing: dynamodb.Billing.onDemand(),
  timeToLiveAttribute: 'expiresAt',
  removalPolicy: RemovalPolicy.DESTROY,
});
```

- `market-dashboard-latest`：銘柄ごとの最新値（キーは `symbol`）
- `market-dashboard-alerts`：急騰・急落の履歴（キーは日付 `day` と、時刻順に並ぶ `sk`）。`expiresAt` の時刻を過ぎた項目は、DynamoDB が自動で削除します（**TTL**）。

テーブルの設計は 06 章で詳しく説明します。

### ③ AppSync Events

```ts
const eventApi = new appsync.EventApi(this, 'EventApi', {
  apiName: 'market-dashboard-events',
  authorizationConfig: {
    authProviders: [
      { authorizationType: appsync.AppSyncAuthorizationType.API_KEY, apiKeyConfig: { name: 'dashboard', ... } },
      { authorizationType: appsync.AppSyncAuthorizationType.IAM },
    ],
    ...
  },
});
eventApi.addChannelNamespace('MarketNamespace', {
  channelNamespaceName: 'market',
  authorizationConfig: {
    publishAuthModeTypes: [appsync.AppSyncAuthorizationType.IAM],
    subscribeAuthModeTypes: [appsync.AppSyncAuthorizationType.API_KEY],
  },
});
```

- **Event API** は、WebSocket でイベントを配信する API です。
- **チャネル名前空間** `market` を作ります。`/market/prices`（価格）と `/market/alerts`（アラート）のように、`/market/…` で始まるチャネルを自由に使えます。
- **発行 (publish) は IAM だけ**、**購読 (subscribe) は API キー** で許可しています。ブラウザに渡す API キーでは、イベントを発行できません（06 章）。

### ④ Flink のアプリのコード（S3 アセット）

```ts
const flinkCode = new s3assets.Asset(this, 'FlinkCode', {
  path: path.join(__dirname, '..', '..', 'flink'),
  exclude: ['__pycache__', '*.pyc', '.gitkeep', '*.part'],
});
```

![Flink のアプリがデプロイされるまで](../images/flink-deploy.svg)

`flink/` フォルダ（`main.py` と、02 章でダウンロードしたコネクタの JAR）を **zip にして S3 にアップロード** します。これを CDK の **アセット** と呼びます。アップロード先は、02 章のブートストラップで作られた S3 バケットです。

`main.py` を書き換えて `cdk deploy` し直すと、新しい zip がアップロードされ、Flink のアプリの設定も自動で新しい zip に切り替わります。

### ⑤ Flink 用の IAM ロール

```ts
const flinkRole = new iam.Role(this, 'FlinkRole', {
  roleName: 'market-dashboard-flink-role',
  assumedBy: new iam.ServicePrincipal('kinesisanalytics.amazonaws.com', {
    conditions: { StringEquals: { 'aws:SourceAccount': this.account } },
  }),
});
flinkCode.grantRead(flinkRole);
ticksStream.grantRead(flinkRole);
signalsStream.grantWrite(flinkRole);
```

Managed Service for Apache Flink が、このロールを **引き受けて** 動きます。許可しているのは次の 4 つだけです。

| 権限 | 理由 |
|---|---|
| S3 のアセットを読む | アプリの zip を取り出す |
| `ticks` を読む | 入力 |
| `signals` に書く | 出力 |
| CloudWatch Logs に書く | アプリのログ（ロググループ `/aws/kinesis-analytics/market-dashboard-flink`） |

> [!NOTE]
> `aws:SourceAccount` の条件は、「自分のアカウントの Flink のアプリだけが、このロールを使える」ようにするためのものです（**混乱した代理** 問題への対策）。

### ⑥ Managed Service for Apache Flink のアプリ

```ts
const flinkApp = new kda.CfnApplication(this, 'FlinkApp', {
  applicationName: 'market-dashboard-flink',
  runtimeEnvironment: 'FLINK-1_20',
  serviceExecutionRole: flinkRole.roleArn,
  applicationConfiguration: {
    applicationCodeConfiguration: {
      codeContentType: 'ZIPFILE',
      codeContent: { s3ContentLocation: { bucketArn: flinkCode.bucket.bucketArn, fileKey: flinkCode.s3ObjectKey } },
    },
    environmentProperties: {
      propertyGroups: [
        { propertyGroupId: 'kinesis.analytics.flink.run.options',
          propertyMap: { python: 'main.py', jarfile: 'lib/flink-sql-connector-aws-kinesis-streams-5.1.0-1.20.jar' } },
        { propertyGroupId: 'MarketConfig', propertyMap: { TicksStreamArn: ..., SignalsStreamArn: ..., SpikeThresholdPct: '3', ... } },
      ],
    },
    flinkApplicationConfiguration: {
      parallelismConfiguration: { configurationType: 'CUSTOM', parallelism: 1, parallelismPerKpu: 1, autoScalingEnabled: false },
      ...
    },
    applicationSnapshotConfiguration: { snapshotsEnabled: false },
  },
});
```

Managed Service for Apache Flink には、CDK の安定版の **L2 コンストラクトがまだない** ため、CloudFormation のリソースをそのまま書く **L1 コンストラクト**（`Cfn…`）を使っています。

| 設定 | 意味 |
|---|---|
| `runtimeEnvironment: 'FLINK-1_20'` | Apache Flink 1.20 で動かす |
| `kinesis.analytics.flink.run.options` | **PyFlink 専用の決まった名前** のプロパティグループ。実行する Python ファイル (`python`) と、同梱する JAR (`jarfile`) を、zip の中の場所で指定する |
| `MarketConfig` | `main.py` が読む設定（ストリームの ARN、しきい値など）。コードに直接書かずに、ここから渡す |
| `parallelism: 1` | 並列度 1、**1 KPU**。学習用の最小構成で、自動スケーリングもしない |
| `snapshotsEnabled: false` | 停止するときにスナップショット（状態の保存）を取らない。停止・削除が速くなる（学習用） |

> [!IMPORTANT]
> **CloudFormation は Flink のアプリを「作る」だけで、「起動」はしません。** デプロイ直後のアプリは **準備完了 (READY)** という停止状態です。KPU の課金は、05 章で自分で起動したときから始まります。

> [!NOTE]
> Flink のバージョンについて：2026 年 12 月時点で、Managed Service for Apache Flink は Flink 2.2 / 2.3 にも対応しています。この教材では、Apache Flink コミュニティの長期サポート版 (LTS) で、PyFlink とコネクタの情報が豊富な **1.20** を使っています。2.x に上げるには、コネクタも 2.x 用（6.x）に変える必要があります（09 章）。

### ⑦ Lambda (writer)

```ts
writer.addEventSource(new lambdaEventSources.KinesisEventSource(signalsStream, {
  startingPosition: lambda.StartingPosition.LATEST,
  batchSize: 100,
  maxBatchingWindow: Duration.seconds(0),
  retryAttempts: 2,
}));
eventApi.grantPublish(writer);
```

- `signals` から最大 100 件ずつ受け取ります。**`maxBatchingWindow: 0`** で、レコードがたまるのを待たずにすぐ呼び出します（遅延を小さくするため。07 章）。
- `grantPublish` で、AppSync Events に **IAM で発行する権限** を、この Lambda だけに与えています。
- DynamoDB の 2 つのテーブルには **書き込みだけ** を許可しています。

### ⑧ Lambda (snapshot) と関数 URL

```ts
const snapshotUrl = snapshot.addFunctionUrl({
  authType: lambda.FunctionUrlAuthType.NONE,
  cors: { allowedOrigins: ['*'], allowedMethods: [lambda.HttpMethod.GET] },
});
```

**関数 URL** は、API Gateway を使わずに、Lambda に直接 HTTPS の URL を付ける機能です。ダッシュボードを開いたときに 1 回だけ呼ばれ、DynamoDB の最新値とアラートを返します。DynamoDB には **読み取りだけ** を許可しています。

> [!WARNING]
> この関数 URL は **学習用のため認証がありません**（`authType: NONE`）。URL を知っていれば誰でも読めるので、公開しないでください。本番では `AWS_IAM` 認証にするか、API Gateway + Cognito などでログインした人だけが使えるようにします。

### ⑨ 出力 (Outputs)

デプロイ後に使う値を表示します。とくに **`DashboardConfig`** は、07 章でダッシュボードに貼り付ける設定（関数 URL、AppSync Events のエンドポイント、API キー）を 1 つの JSON にまとめたものです。

> [!WARNING]
> `DashboardConfig` には **API キー** が含まれています。学習用に、CloudFormation の出力として表示しています。本番では、API キーを出力やコードに書かず、Cognito などのログインで購読を許可します。

## 3. デプロイ前の確認

`infra` フォルダで実行します。

```bash
npx cdk diff
```

緑色の `[+]` が「これから作られるリソース」です。`AWS::KinesisAnalyticsV2::Application`（Flink のアプリ）や `AWS::AppSync::Api`（Event API）が含まれていることを確認しましょう。

> [!TIP]
> `Flink のコネクタが見つかりません` というエラーが出た場合は、02 章の手順 8（`python download_connector.py`）を実行してください。

## 4. デプロイ

```bash
npx cdk deploy
```

- IAM の変更の確認で `Do you wish to deploy these changes (y/n)?` と聞かれたら `y` を入力します。
- **完了まで 5〜10 分** ほどかかります。

成功すると、最後にこのような **Outputs** が表示されます。

```text
 ✅  MarketDashboardStack

Outputs:
MarketDashboardStack.DashboardConfig = {"snapshotUrl":"https://abcdefg….lambda-url.ap-northeast-1.on.aws/","httpDns":"xxxxxxxx.appsync-api.ap-northeast-1.amazonaws.com","realtimeDns":"xxxxxxxx.appsync-realtime-api.ap-northeast-1.amazonaws.com","apiKey":"da2-…"}
MarketDashboardStack.EventsHttpDns = xxxxxxxx.appsync-api.ap-northeast-1.amazonaws.com
MarketDashboardStack.EventsRealtimeDns = xxxxxxxx.appsync-realtime-api.ap-northeast-1.amazonaws.com
MarketDashboardStack.FlinkAppName = market-dashboard-flink
MarketDashboardStack.SignalsStreamName = market-dashboard-signals
MarketDashboardStack.SnapshotUrl = https://abcdefg….lambda-url.ap-northeast-1.on.aws/
MarketDashboardStack.TicksStreamName = market-dashboard-ticks
```

**`DashboardConfig` は 07 章で使う** ので、`=` の右側（`{` から `}` まで）をメモしておきましょう。

> [!NOTE]
> Outputs を見失った場合は、次のコマンドで再表示できます。
> ```bash
> aws cloudformation describe-stacks --stack-name MarketDashboardStack --query "Stacks[0].Outputs" --output table
> ```

## 5. コンソールで確認してみよう

リージョンが **東京** になっていることを確認してから、次のリソースを確認しましょう。

| コンソール | 確認するもの |
|---|---|
| CloudFormation | スタック `MarketDashboardStack` が `CREATE_COMPLETE` |
| Kinesis → データストリーム | `market-dashboard-ticks` と `market-dashboard-signals` |
| Managed Apache Flink → アプリケーション | `market-dashboard-flink`（ステータスが **準備完了 / Ready**） |
| DynamoDB → テーブル | `market-dashboard-latest` と `market-dashboard-alerts` |
| AppSync → API | `market-dashboard-events`（種類が **Event API**） |
| Lambda → 関数 | `market-dashboard-writer`、`market-dashboard-snapshot` |

Flink のアプリを開き、**設定 (Configuration)** の **ランタイムプロパティ** に、`kinesis.analytics.flink.run.options` と `MarketConfig` の 2 つのグループが入っていることも確認しておきましょう。

> [!NOTE]
> コンソールのメニュー名や表示は、変更されることがあります。見つからない場合は、上部の検索ボックスにサービス名を入れて探してください。

---

## ✅ チェックリスト

- [ ] `npx cdk deploy` が成功し、Outputs が表示された
- [ ] `DashboardConfig` の値をメモした
- [ ] Flink のアプリ `market-dashboard-flink` が **準備完了 (READY)** になっていることを確認した

## 💡 考えてみよう

- ストリームの名前や ARN を `main.py` に直接書かず、プロパティグループ `MarketConfig` で渡しているのはなぜでしょうか？
- Flink のアプリを「作ったらすぐ起動する」ようにしていないのは、この教材ではどんな利点がありますか？

<details>
<summary>解答例</summary>

- ストリームの ARN はアカウントやリージョンごとに変わるからです。設定をコードの外に出しておけば、同じ zip を別の環境でもそのまま使えます。しきい値などを変えるときも、`cdk.json` を変えて再デプロイするだけで済みます。
- Flink は実行中だけ KPU の時間課金がかかるからです。デプロイしただけでは課金が始まらないので、「使うときだけ起動する」運用がしやすくなります。

</details>

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 データを流す →](04-ticker.md)
