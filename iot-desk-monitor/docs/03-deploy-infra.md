# 03 インフラを構築しよう (CDK)

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 デバイス接続 →](04-device.md)

## この章のゴール

- CDK のコードを読んで、**どんなリソースが作られるか** を説明できる
- コマンド 1 つで、すべてのリソースをデプロイできる

---

## 1. CDK のしくみ

**AWS CDK** は、TypeScript などのプログラミング言語でインフラを書くツールです。

```text
TypeScript のコード ──(cdk synth)──▶ CloudFormation テンプレート ──(cdk deploy)──▶ AWS 上のリソース
```

- コンソールでポチポチ作る方法と違い、**何度でも同じ環境を作れて、まとめて消せる** のが利点です。
- コードなので、Git で変更履歴を管理したり、レビューしたりできます。

## 2. コードを読んでみよう

ファイルは 2 つだけです。

| ファイル | 役割 |
|---|---|
| `infra/bin/app.ts` | エントリーポイント。スタック（リソースのまとまり）を 1 つ作る |
| `infra/lib/desk-monitor-stack.ts` | リソースの定義本体 |

`desk-monitor-stack.ts` をエディタで開き、次の説明と見比べてください。コメントの番号と対応しています。

### ① Kinesis Data Streams

```ts
const stream = new kinesis.Stream(this, 'TelemetryStream', {
  streamName: 'desk-monitor-stream',
  streamMode: kinesis.StreamMode.PROVISIONED,
  shardCount: 1, // 学習用なので 1 シャードで十分
  retentionPeriod: Duration.hours(24),
});
```

- **シャード数 1**：1 台のデバイスが 10 秒に 1 回送る程度なら、1 シャードで余裕です。
- **保持期間 24 時間**：Kinesis に入ったデータは 24 時間保存され、その間は何度でも読み直せます。

### ② DynamoDB

```ts
const table = new dynamodb.Table(this, 'ReadingsTable', {
  tableName: 'DeskMonitorReadings',
  partitionKey: { name: 'deviceId', type: dynamodb.AttributeType.STRING },
  sortKey: { name: 'ts', type: dynamodb.AttributeType.NUMBER },
  billingMode: dynamodb.BillingMode.PAY_PER_REQUEST,
  timeToLiveAttribute: 'expiresAt', // 7 日後に自動削除
  ...
});
```

- **パーティションキー `deviceId`** と **ソートキー `ts`** の組み合わせで、「デバイスごとの時系列データ」を表します。詳しくは 05 章で説明します。
- **オンデマンド課金 (`PAY_PER_REQUEST`)**：読み書きした分だけ課金されます。
- **TTL (`expiresAt`)**：この属性の時刻を過ぎた項目は、DynamoDB が自動で削除します。

### ③ SNS

CO2 アラートを送る **トピック** を作り、デプロイ時に指定したメールアドレスを **購読者** として登録します。

### ④ Lambda (processor)

```ts
processor.addEventSource(
  new lambdaEventSources.KinesisEventSource(stream, {
    startingPosition: lambda.StartingPosition.LATEST,
    batchSize: 100,
    maxBatchingWindow: Duration.seconds(5),
    retryAttempts: 3,
  }),
);
```

- **イベントソースマッピング**：Lambda のサービスが Kinesis を **ポーリング（定期的に確認）** し、データがあれば関数を呼び出します。
- **`batchSize: 100`**：1 回の呼び出しで最大 100 件をまとめて渡します。
- **`maxBatchingWindow`**：最大 5 秒待ってデータを貯めてから呼び出します（呼び出し回数を減らすため）。
- `table.grantReadWriteData(processor)` のような **grant 系メソッド** は、必要最小限の IAM 権限を自動で付けてくれます。

### ⑤ IoT Core（モノ・ポリシー・ルール）

**モノ (Thing)** は、デバイスの台帳です。名前は `desk-01` です。

**ポリシー** は、「このデバイスは何をしてよいか」を決めるルールです。

```ts
const thingVar = '${iot:Connection.Thing.ThingName}';
...
{ Effect: 'Allow', Action: 'iot:Publish',
  Resource: [ iotArn(`topic/desk/${thingVar}/telemetry`), ... ] },
```

`${iot:Connection.Thing.ThingName}` は **ポリシー変数** です。接続してきたモノの名前（例：`desk-01`）に置き換わるので、**各デバイスは自分のトピックにしか送信できません**。他人になりすましてデータを送ることを防げます。

**ルール** は、届いたメッセージを SQL で選んで、別のサービスへ転送する仕組みです。

```sql
SELECT *, topic(2) AS deviceId, timestamp() AS receivedAt FROM 'desk/+/telemetry'
```

詳しくは 04 章で説明します。転送に失敗した場合は、**エラーアクション** でロググループ `/desk-monitor/iot-rule-errors` に記録されます。

### ⑥ API Gateway + Lambda (api)

ダッシュボード用に `GET /readings` という API を作ります。
**CORS** を許可しているので、PC 上の HTML ファイルからも呼び出せます。

> [!WARNING]
> この API は **学習用のため認証がありません**。URL を知っていれば誰でもデータを読めるので、SNS などに URL を公開しないでください。

### ⑦ 出力 (Outputs)

デプロイ後に使う値（API の URL など）を、画面に表示するための設定です。

## 3. デプロイ前の確認

`infra` フォルダで、どんなリソースが作られるかを確認します。

```bash
cd infra
npx cdk diff -c alertEmail=あなたのメールアドレス
```

緑色の `[+]` が「これから作られるリソース」です。IAM の権限変更も一覧で表示されるので、目を通してみましょう。

> [!TIP]
> `npx cdk synth` を実行すると、CDK が生成した CloudFormation テンプレート（YAML）を見られます。TypeScript の数十行が、何百行もの YAML になることを確認してみましょう。

## 4. デプロイ

```bash
npx cdk deploy -c alertEmail=あなたのメールアドレス
```

- `-c alertEmail=...` で、CO2 アラートの送り先を指定します（**学校や自分のメールアドレス**）。
- IAM の変更について `Do you wish to deploy these changes (y/n)?` と聞かれたら、`y` を入力します。
- 完了まで **3〜5 分** ほどかかります。

成功すると、最後にこのような **Outputs** が表示されます。

```text
 ✅  DeskMonitorStack

Outputs:
DeskMonitorStack.AlertTopicArn = arn:aws:sns:ap-northeast-1:123456789012:DeskMonitorAlerts
DeskMonitorStack.ApiUrl = https://abcde12345.execute-api.ap-northeast-1.amazonaws.com/readings
DeskMonitorStack.DevicePolicyName = DeskMonitorDevicePolicy
DeskMonitorStack.StreamName = desk-monitor-stream
DeskMonitorStack.TableName = DeskMonitorReadings
DeskMonitorStack.ThingName = desk-01
```

**`ApiUrl` は 06 章で使う** ので、メモしておきましょう。

> [!NOTE]
> Outputs を見失った場合は、次のコマンドで再表示できます。
> ```bash
> aws cloudformation describe-stacks --stack-name DeskMonitorStack --query "Stacks[0].Outputs" --output table
> ```

## 5. メールの購読を承認する

デプロイ直後に、AWS Notifications から **「AWS Notification - Subscription Confirmation」** というメールが届きます。
本文の **Confirm subscription** リンクをクリックしてください。**これをしないとアラートメールが届きません。**

> [!TIP]
> メールが見当たらない場合は、迷惑メールフォルダを確認してください。

## 6. コンソールで確認してみよう

AWS マネジメントコンソールで、次のリソースができていることを確認しましょう（リージョンが **東京** になっていることを確認）。

| コンソール | 確認するもの |
|---|---|
| CloudFormation | スタック `DeskMonitorStack` が `CREATE_COMPLETE` |
| IoT Core → 管理 → モノ | `desk-01` |
| IoT Core → セキュリティ → ポリシー | `DeskMonitorDevicePolicy` |
| IoT Core → メッセージのルーティング → ルール | `DeskTelemetryToKinesis` |
| Kinesis → データストリーム | `desk-monitor-stream`（アクティブ） |
| Lambda → 関数 | `desk-monitor-processor`、`desk-monitor-api` |
| DynamoDB → テーブル | `DeskMonitorReadings` |

---

## ✅ チェックリスト

- [ ] `npx cdk deploy` が成功し、Outputs が表示された
- [ ] `ApiUrl` をメモした
- [ ] SNS の購読確認メールで **Confirm subscription** をクリックした
- [ ] コンソールで各リソースを確認した

## 💡 考えてみよう

- ポリシー変数 `${iot:Connection.Thing.ThingName}` を使わずに `topic/desk/*/telemetry` と書いた場合、どんな問題が起きるでしょうか？

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 デバイス接続 →](04-device.md)
