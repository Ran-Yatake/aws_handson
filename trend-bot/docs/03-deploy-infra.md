# 03 インフラを構築しよう (CDK)

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 データを集める →](04-collect.md)

## この章のゴール

- CDK のコードを読んで、**どんなリソースが作られるか** を説明できる
- コマンド 1 つで、すべてのリソースをデプロイできる

> [!IMPORTANT]
> **OpenSearch のドメインの作成には 15〜25 分かかります。** 先に「4. デプロイ」のコマンドを実行してから、待っている間にコードを読むのがおすすめです。

---

## 1. コードの構成

| ファイル | 役割 |
|---|---|
| `infra/bin/app.ts` | エントリーポイント。`sources.json` を読み込んで、スタックを 1 つ作る |
| `infra/lib/trend-bot-stack.ts` | リソースの定義本体 |
| `infra/sources.json` | 収集するデータソースの設定（最初は Hacker News だけ） |

`trend-bot-stack.ts` をエディタで開き、次の説明と見比べてください。コメントの番号と対応しています。

## 2. コードを読んでみよう

### ① Secrets Manager

```ts
const adminSecret = new secretsmanager.Secret(this, 'OpenSearchAdminSecret', {
  secretName: 'trend-bot/opensearch-admin',
  generateSecretString: {
    secretStringTemplate: JSON.stringify({ username: 'admin' }),
    generateStringKey: 'password',
    passwordLength: 20,
    requireEachIncludedType: true,
    ...
  },
});
```

OpenSearch の管理者ユーザー `admin` の **パスワードを自動で生成** し、Secrets Manager に保存します。

- パスワードを **コードに書かない** のがポイントです。コードを GitHub に公開しても、パスワードは漏れません。
- OpenSearch のパスワードには「大文字・小文字・数字・記号をすべて含む」という条件があるため、`requireEachIncludedType: true` にしています。

### ② OpenSearch Service

```ts
const domain = new opensearch.Domain(this, 'Domain', {
  domainName: 'trend-bot',
  version: opensearch.EngineVersion.OPENSEARCH_2_19,
  capacity: { dataNodes: 1, dataNodeInstanceType: 't3.small.search', ... },
  ebs: { volumeSize: 10, volumeType: ec2.EbsDeviceVolumeType.GP3 },
  useUnsignedBasicAuth: true,
  fineGrainedAccessControl: {
    masterUserName: 'admin',
    masterUserPassword: adminSecret.secretValueFromJson('password'),
  },
});
```

- **ドメイン**：OpenSearch のサーバーのまとまりのことです。今回は、学習用に一番小さいサーバー (`t3.small.search`) を **1 台** だけ使います。本番では、故障に備えて 3 台以上を複数の AZ に置きます。
- **`useUnsignedBasicAuth: true`**：ユーザー名とパスワード（**Basic 認証**）でログインできるようにします。同時に、HTTPS 必須・通信の暗号化・保存データの暗号化・**きめ細かなアクセス制御 (FGAC)** が有効になります。
- **`fineGrainedAccessControl`**：管理者ユーザーと、そのパスワード（①の Secrets Manager から取得）を設定します。

### ③ Kinesis Data Streams

```ts
const stream = new kinesis.Stream(this, 'Stream', {
  streamName: 'trend-bot-stream',
  shardCount: 1,
  retentionPeriod: Duration.hours(24),
});
```

1 シャード、保持期間 24 時間のストリームです。

### ④ Lambda (collector) と EventBridge Scheduler

```ts
new scheduler.Schedule(this, 'CollectSchedule', {
  scheduleName: 'trend-bot-collect',
  schedule: scheduler.ScheduleExpression.rate(Duration.minutes(props.collectEveryMinutes)),
  target: new schedulerTargets.LambdaInvoke(collector, { ... }),
});
```

15 分ごとに collector を起動します。間隔は `cdk.json` の `collectEveryMinutes` で変えられます。詳しくは 04 章で説明します。

collector には、収集するデータソースの設定（`sources.json` の中身）を **環境変数** `SOURCES` で渡しています。

### ⑤ Lambda (analyzer)

```ts
analyzer.addToRolePolicy(new iam.PolicyStatement({
  actions: ['comprehend:BatchDetectSentiment', 'comprehend:BatchDetectKeyPhrases'],
  resources: ['*'],
}));
analyzer.addEventSource(new lambdaEventSources.KinesisEventSource(stream, {
  startingPosition: lambda.StartingPosition.TRIM_HORIZON,
  batchSize: 100,
  maxBatchingWindow: Duration.seconds(10),
}));
```

- Comprehend の 2 つの API **だけ** を呼べる権限を付けています。Comprehend の組み込みの分析機能は、特定のリソースを持たないので `resources: ['*']` になります。
- Kinesis から最大 100 件ずつ、最大 10 秒待ってまとめて受け取ります。
- **`TRIM_HORIZON`**：ストリームに残っている **一番古いデータから** 読み始めます（`LATEST` にすると、これから届くデータだけを読みます）。

### ⑥ API Gateway + Lambda (api)

トレンドページ用に `GET /trends` という API を作ります。CORS を許可しているので、PC 上の HTML ファイルからも呼び出せます。

> [!WARNING]
> この API は **学習用のため認証がありません**。URL を知っていれば誰でも集計結果を読めるので、公開しないでください。

### ⑦ 出力 (Outputs)

デプロイ後に使う値（Dashboards の URL、API の URL など）を表示します。

> [!NOTE]
> 3 つの Lambda は、同じフォルダ `lambda/trend/` のコードを使い、`handler` の設定（`collector.handler`、`analyzer.handler`、`api.handler`）で呼び出す関数を切り替えています。共通のヘルパー `os_client.py` を 1 か所にまとめるためです。

## 3. デプロイ前の確認

```bash
cd infra
npx cdk diff
```

緑色の `[+]` が「これから作られるリソース」です。

## 4. デプロイ

```bash
npx cdk deploy
```

- `Do you wish to deploy these changes (y/n)?` と聞かれたら `y` を入力します。
- **完了まで 20〜30 分** ほどかかります（ほとんどが OpenSearch のドメインの作成時間です）。ターミナルはそのままにして、待ちましょう。

成功すると、最後にこのような **Outputs** が表示されます。

```text
 ✅  TrendBotStack

Outputs:
TrendBotStack.AdminSecretName = trend-bot/opensearch-admin
TrendBotStack.ApiUrl = https://abcde12345.execute-api.ap-northeast-1.amazonaws.com/trends
TrendBotStack.DashboardsUrl = https://search-trend-bot-xxxxxxxxxxxx.ap-northeast-1.es.amazonaws.com/_dashboards
TrendBotStack.StreamName = trend-bot-stream
```

**`ApiUrl` と `DashboardsUrl` は後の章で使う** ので、メモしておきましょう。

> [!NOTE]
> Outputs を見失った場合は、次のコマンドで再表示できます。
> ```bash
> aws cloudformation describe-stacks --stack-name TrendBotStack --query "Stacks[0].Outputs" --output table
> ```

## 5. コンソールで確認してみよう

リージョンが **東京** になっていることを確認してから、次のリソースを確認しましょう。

| コンソール | 確認するもの |
|---|---|
| CloudFormation | スタック `TrendBotStack` が `CREATE_COMPLETE` |
| Amazon OpenSearch Service → ドメイン | `trend-bot`（ドメインの処理ステータスが **アクティブ**） |
| Amazon EventBridge → スケジュール | `trend-bot-collect`（レート：15 分） |
| Kinesis → データストリーム | `trend-bot-stream` |
| Lambda → 関数 | `trend-bot-collector`、`trend-bot-analyzer`、`trend-bot-api` |
| Secrets Manager → シークレット | `trend-bot/opensearch-admin` |

デプロイが終わった時点で、Scheduler がすでに動き始めています。15 分以内に最初の収集が行われます。

---

## ✅ チェックリスト

- [ ] `npx cdk deploy` が成功し、Outputs が表示された
- [ ] `ApiUrl` と `DashboardsUrl` をメモした
- [ ] OpenSearch のドメインが **アクティブ** になっていることを確認した

## 💡 考えてみよう

- パスワードを `masterUserPassword: SecretValue.unsafePlainText('Passw0rd!')` のようにコードに直接書くと、どんな問題があるでしょうか？
- 本番環境で OpenSearch のサーバーを 1 台にすると、どんなリスクがあるでしょうか？

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 データを集める →](04-collect.md)
