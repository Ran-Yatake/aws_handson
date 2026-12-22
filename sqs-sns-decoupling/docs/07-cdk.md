# 07 答え合わせ：同じ構成をコードで作る（CDK）

[← 06 SNS で通知とファンアウト](06-sns-fanout.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)

## この章のゴール

- **AWS CDK** が何をするもので、コンソールでの作業とどう違うかを説明できる
- `infra/` の CDK のコード ①〜⑨ を読み、コンソールで作ったものとの **対応** がわかる
- `cdk synth` で、キュー・DLQ・トリガー・購読・フィルターポリシーがテンプレートになっていることを確かめた
- CDK でスタックをデプロイし、同じ動きをすることを確かめた

---

## 1. CDK とは

**AWS CDK（Cloud Development Kit）** は、AWS の構成を **プログラム（この教材では TypeScript）** で書くための道具です。CDK のコードは、`cdk synth` で **CloudFormation のテンプレート**（構成の設計書）に変換され、`cdk deploy` で **CloudFormation** がその通りにリソースを作ります。

| | コンソール（03〜06 章） | CDK（この章） |
|---|---|---|
| 作り方 | 画面をクリックして 1 つずつ | コードに書いて、コマンド 1 つで |
| もう一度作る | 同じ手順をもう一度（設定の入れ忘れが起きやすい） | 同じコードで **何度でも同じもの** |
| 権限やポリシー | 自分で付ける（管理ポリシーで広めになりがち） | **必要な権限を、必要なリソースだけに** 自動で付けてくれる |
| 何を作ったかの記録 | 自分のメモ頼み | **コードそのものが記録**（Git でレビュー・履歴） |
| 消すとき | 作った順の逆に 1 つずつ | `cdk destroy` で **まとめて** |

このように、構成をコードで管理することを **Infrastructure as Code（IaC）** と呼びます。

![コンソール編と CDK 版のちがい](../images/console-vs-cdk.svg)

CDK 版は、名前の先頭を `sqs-sns-decoupling-` にしているので、コンソール編のものと **同じアカウントに並べて** 置けます。

## 2. 準備

この章では、**自分の PC** で CDK を動かします。

| ツール | バージョンの目安 | 確認コマンド |
|---|---|---|
| Node.js | 22 以上（LTS 推奨） | `node --version` |
| AWS CLI | v2（02 章で設定済み） | `aws sts get-caller-identity` |

`infra` フォルダで、必要なパッケージを入れます。

```bash
cd sqs-sns-decoupling/infra
npm install
```

**CDK のブートストラップ**（CDK がデプロイに使う S3 バケットや IAM ロールを、アカウントとリージョンに 1 回だけ作る作業）をします。すでにほかの教材でブートストラップ済みなら、もう一度実行しても問題ありません。

```bash
npx cdk bootstrap
```

## 3. コードを読む

| ファイル | 役割 |
|---|---|
| `infra/cdk.json` | 設定値（リージョン・通知先のメール・高額の金額・FIFO キューを作るか） |
| `infra/bin/app.ts` | 設定を読み、スタック `SqsSnsDecouplingStack` を作る |
| `infra/lib/sqs-sns-decoupling-stack.ts` | 本体。①〜⑨ の番号のコメントがある |
| `lambda/stock_worker/app.py` | 05 章で貼り付けたのと **同じファイル**。CDK がそのまま Lambda にアップロードする |

`infra/lib/sqs-sns-decoupling-stack.ts` を開き、番号ごとに読んでいきましょう。

### ① 共通の設定：名前の先頭とタグ

```ts
const project = 'sqs-sns-decoupling';
Tags.of(this).add('Project', project);
```

スタックの中のすべてのリソースに、`Project=sqs-sns-decoupling` のタグが付きます。コンソール編で手で付けたタグと同じです。

### ② デッドレターキュー

```ts
const stockDlq = new sqs.Queue(this, 'StockDlq', {
  queueName: `${project}-stock-dlq`,
  retentionPeriod: Duration.days(14),
  removalPolicy: RemovalPolicy.DESTROY,
});
```

04 章の `shioridou-stock-dlq` と同じく、保持期間を **14 日** にしています（標準キューの DLQ はソースキューより長く）。`removalPolicy: DESTROY` は、`cdk destroy` のときに **キューも削除する** という意味です（中のメッセージも消えます）。

### ③ 在庫引当のキュー

```ts
const stockQueue = new sqs.Queue(this, 'StockQueue', {
  queueName: `${project}-stock-queue`,
  visibilityTimeout: Duration.seconds(60),      // Lambda のタイムアウト（10 秒）の 6 倍
  receiveMessageWaitTime: Duration.seconds(20), // ロングポーリング
  retentionPeriod: Duration.days(4),
  encryption: sqs.QueueEncryption.SQS_MANAGED,  // SSE-SQS
  deadLetterQueue: { queue: stockDlq, maxReceiveCount: 3 },
});
```

| コード | コンソールの画面 |
|---|---|
| `visibilityTimeout` | 可視性タイムアウト（05 章で 60 秒に変えた） |
| `receiveMessageWaitTime` | メッセージ受信待機時間（03 章で 20 秒に変えた） |
| `retentionPeriod` | メッセージ保持期間 |
| `encryption: SQS_MANAGED` | サーバー側の暗号化：SSE-SQS |
| `deadLetterQueue` | デッドレターキュー：有効・最大受信数 3（04 章） |

### ④ 在庫引当の Lambda 関数

```ts
const workerLogs = new logs.LogGroup(this, 'StockWorkerLogs', {
  logGroupName: `/aws/lambda/${workerName}`,
  retention: logs.RetentionDays.ONE_WEEK,
  removalPolicy: RemovalPolicy.DESTROY,
});
const worker = new lambda.Function(this, 'StockWorker', {
  functionName: workerName,
  runtime: lambda.Runtime.PYTHON_3_12,
  handler: 'app.handler',
  code: lambda.Code.fromAsset(path.join(__dirname, '..', '..', 'lambda', 'stock_worker')),
  timeout: Duration.seconds(10),
  environment: { FAIL_BOOK_IDS: 'BK-999', FAILURE_MODE: 'partial' },
  logGroup: workerLogs,
});
```

- `code` で、`lambda/stock_worker` フォルダを **そのまま** アップロードします。コンソール編で貼り付けたのと同じコードです。ファイル名が `app.py` なので、ハンドラーは `app.handler` です。
- **ロググループ** を自分で作り、**保持期間を 1 週間** にしています。コンソール編では、Lambda が最初に動いたときに **保持期間「失効しない」** のロググループが自動で作られます（08 章で手で消します）。
- `FAILURE_MODE` は最初から **`partial`**（部分バッチ応答）です。

### ⑤ トリガー（イベントソースマッピング）

```ts
worker.addEventSource(new lambdaEventSources.SqsEventSource(stockQueue, {
  batchSize: 10,
  reportBatchItemFailures: true, // 部分バッチ応答
  maxConcurrency: 2,
}));
```

05 章の「トリガーを追加」と同じです。**`addEventSource` を書くだけで、CDK が実行ロールに `sqs:ReceiveMessage`・`sqs:DeleteMessage` などを、このキューの ARN だけに対して** 付けてくれます。05 章で付けた `AWSLambdaSQSQueueExecutionRole`（すべてのキューが対象）より、**権限が狭い** ことに注目してください。

### ⑥ メール通知・ポイントのキュー

```ts
const queueDefaults = { visibilityTimeout: Duration.seconds(30), receiveMessageWaitTime: Duration.seconds(20), ... };
const mailQueue = new sqs.Queue(this, 'MailQueue', { queueName: `${project}-mail-queue`, ...queueDefaults });
const pointsQueue = new sqs.Queue(this, 'PointsQueue', { queueName: `${project}-points-queue`, ...queueDefaults });
```

同じ設定を `queueDefaults` にまとめて使い回しています。コードならではの書き方です。

### ⑦ SNS トピックとファンアウト

```ts
const topic = new sns.Topic(this, 'OrderEvents', { topicName: `${project}-order-events`, ... });
topic.addSubscription(new subs.SqsSubscription(stockQueue, { rawMessageDelivery: true }));
topic.addSubscription(new subs.SqsSubscription(mailQueue, { rawMessageDelivery: true }));
topic.addSubscription(new subs.SqsSubscription(pointsQueue, {
  rawMessageDelivery: true,
  filterPolicy: { member: sns.SubscriptionFilter.stringFilter({ allowlist: ['true'] }) },
}));
```

- `SqsSubscription` は、購読を作るだけでなく、**キューのアクセスポリシー**（SNS からの `sqs:SendMessage` を、このトピックからだけ許可）も **自動で** 作ります。06 章で「SQS の画面から購読」したときと同じです。
- `rawMessageDelivery: true` が **raw メッセージ配信**、`filterPolicy` が **フィルターポリシー** です。

### ⑧ 高額注文のメール通知（任意）

```ts
if (props.notifyEmail) {
  topic.addSubscription(new subs.EmailSubscription(props.notifyEmail, {
    filterPolicy: { amount: sns.SubscriptionFilter.numericFilter({ greaterThanOrEqualTo: props.highValueAmount }) },
  }));
}
```

`cdk.json` の `notifyEmail` が空（既定）なら、メールの購読は作りません。デプロイのときに `-c notifyEmail=<自分のアドレス>` で指定すると作られ、**確認のメール** が届きます。

> [!CAUTION]
> 自分のメールアドレスを `cdk.json` に書いて **Git にコミットしない** ようにしましょう。コマンドの `-c` で渡すのがおすすめです。

同じ場所に、`createFifoQueue` が `true` のときだけ作る **FIFO キュー** `sqs-sns-decoupling-test.fifo` もあります（`fifo: true`・`contentBasedDeduplication: true`）。

### ⑨ 出力

デプロイが終わると、**トピックの ARN**・**キューの URL**・**動作確認のコマンド** が表示されます。

## 4. synth で CloudFormation のテンプレートを見る

```bash
npx cdk synth
```

画面に、CDK が作った CloudFormation のテンプレート（YAML）が表示されます。次のものを探してみましょう。

- `AWS::SQS::Queue` の `RedrivePolicy`（`deadLetterTargetArn` と `maxReceiveCount: 3`）と `VisibilityTimeout: 60`
- `AWS::SQS::QueuePolicy`（`Principal: Service: sns.amazonaws.com`、`Condition` の `aws:SourceArn`）
- `AWS::Lambda::EventSourceMapping` の `BatchSize: 10`・`FunctionResponseTypes: [ReportBatchItemFailures]`・`ScalingConfig: MaximumConcurrency: 2`
- `AWS::IAM::Policy` の `sqs:ReceiveMessage` などの `Resource`（**このキューの ARN だけ** になっている）
- `AWS::SNS::Subscription` の `RawMessageDelivery: true` と `FilterPolicy: member: ["true"]`

> [!NOTE]
> `cdk synth` は、**AWS の認証情報なしでも動きます**（`fromLookup` などで AWS に問い合わせていないため）。

## 5. デプロイする

```bash
npx cdk deploy
```

メールの購読も試すなら、次のようにします（`you@example.com` は自分のアドレスに）。

```bash
npx cdk deploy -c notifyEmail=you@example.com
```

IAM のロールやポリシーを作ることの確認（`Do you wish to deploy these changes (y/n)?`）が表示されたら、内容を見て `y` を入力します。**2〜4 分** ほどで終わり、次のように出力されます。

```text
 ✅  SqsSnsDecouplingStack

Outputs:
SqsSnsDecouplingStack.QueueStatusCommand = python queue_status.py --prefix sqs-sns-decoupling
SqsSnsDecouplingStack.SendToTopicCommand = python send_orders.py --topic sqs-sns-decoupling-order-events --count 10 --fail 1
SqsSnsDecouplingStack.StockQueueUrl = https://sqs.ap-northeast-1.amazonaws.com/123456789012/sqs-sns-decoupling-stock-queue
SqsSnsDecouplingStack.TopicArn = arn:aws:sns:ap-northeast-1:123456789012:sqs-sns-decoupling-order-events
```

## 6. 動作を確かめる

`tools` フォルダで、出力されたコマンドを実行します。

```bash
python send_orders.py --topic sqs-sns-decoupling-order-events --count 10 --fail 1
python queue_status.py --prefix sqs-sns-decoupling --watch 10
```

1. `sqs-sns-decoupling-mail-queue` に 10 件、`sqs-sns-decoupling-points-queue` に会員の注文の数だけ届きます。
2. `sqs-sns-decoupling-stock-queue` の注文は Lambda が処理し、**BK-999 の 1 件だけ** が、2〜4 分後に `sqs-sns-decoupling-stock-dlq` に移ります（最初から部分バッチ応答なので）。
3. Lambda の画面で `sqs-sns-decoupling-stock-worker` のログを見ます。ロググループ `/aws/lambda/sqs-sns-decoupling-stock-worker` の **保持期間** が **1 週間** になっていることも確かめましょう。
4. 受け取って片付けておきます。

   ```bash
   python receive_orders.py --queue sqs-sns-decoupling-mail-queue
   python receive_orders.py --queue sqs-sns-decoupling-points-queue
   ```

5. コンソールの **CloudFormation** → **スタック** → `SqsSnsDecouplingStack` → **リソース** タブで、作られたものの一覧を見ます。

## 7. 対応表：コンソールで作ったもの ⇔ CDK

| コンソール編（03〜06 章） | CDK（`sqs-sns-decoupling-stack.ts`） | 違い |
|---|---|---|
| `shioridou-stock-dlq`（保持 14 日） | ② `sqs.Queue`（`…-stock-dlq`） | 同じ |
| `shioridou-stock-queue`（03・04・05 章で設定を変えた） | ③ `sqs.Queue`（`…-stock-queue`） | CDK は **最初から最終の設定**（60 秒・20 秒・DLQ） |
| `shioridou-stock-worker`（コードを貼り付け） | ④ `lambda.Function`（`…-stock-worker`） | 同じファイル。ロググループは **保持 1 週間** で CDK が作る |
| 実行ロール＋`AWSLambdaSQSQueueExecutionRole` | ④⑤ CDK が自動で作るロールとポリシー | CDK は **このキューだけ** に絞った権限 |
| トリガー（バッチ 10・最大同時実行数 2・失敗をレポート） | ⑤ `SqsEventSource` | 最初から部分バッチ応答 |
| `shioridou-mail-queue`・`shioridou-points-queue` | ⑥ `sqs.Queue` × 2 | 同じ |
| `shioridou-order-events`、SQS の画面からの購読、raw 配信、フィルター | ⑦ `sns.Topic`・`SqsSubscription` | キューのアクセスポリシーも自動 |
| メールの購読（フィルター：5,000 円以上） | ⑧ `EmailSubscription`（`notifyEmail` のときだけ） | 確認のメールのリンクは、どちらも手で押す |
| `shioridou-test.fifo` | `createFifoQueue=true` のときだけ | 既定では作らない |

> [!NOTE]
> CDK でも、**メールの購読の確認**（Confirm subscription のリンクを押す）は自動にできません。メールアドレスの持ち主の **同意** が必要だからです。

---

## ✅ チェックリスト

- [ ] IaC のよいところを 2 つ以上言える
- [ ] コードの ①〜⑨ と、コンソールの操作の対応がわかる
- [ ] `cdk synth` のテンプレートで、`RedrivePolicy`・`QueuePolicy`・`EventSourceMapping`・`FilterPolicy` を見つけた
- [ ] CDK が付けた Lambda の権限が、05 章の管理ポリシーより狭いことを確かめた
- [ ] `npx cdk deploy` が成功し、トピックへの発行で 3 つのキューに注文が届いた

## 💡 考えてみよう

- CDK でデプロイしたあと、コンソールで `sqs-sns-decoupling-stock-queue` の **可視性タイムアウトを 10 秒に手で変えた** ら、どうなるでしょうか。次に `cdk deploy` したときは？
- `lambda/stock_worker/app.py` を書き換えて `cdk deploy` すると、Lambda はどうなるでしょうか。キューにたまっているメッセージは？

<details>
<summary>解答例</summary>

- コンソールでの変更はすぐに効き、関数のタイムアウト（10 秒）と同じになって、**二重の処理** が起きやすくなります。CloudFormation が知らない変更なので、**ドリフト**（コードと実際の食い違い）と呼ばれます。次に `cdk deploy` しても、テンプレートに変化がなければ、CloudFormation はそのリソースを更新しないので、**10 秒のまま残る** ことがあります。CloudFormation の **ドリフトの検出** で見つけられます。IaC にしたら、**変更はコードで行う** のが原則です。
- CDK が、新しいコードを **アセット** としてアップロードし、Lambda の **コードを更新** します（関数そのものは作り直しません）。キューやメッセージはそのままで、更新が終わったあとに受け取ったメッセージから、新しいコードで処理されます。キューが間にあるので、**更新の間に来た注文も失われません**。

</details>

## 📝 SAA 試験のポイント

- **CloudFormation**（と、その上の CDK）は IaC。**同じ環境を何度でも・別のリージョンにも** 作れる。**ドリフトの検出** で手作業の変更を見つけられる。
- Lambda の SQS トリガーに必要なのは、**実行ロールの `sqs:ReceiveMessage`・`sqs:DeleteMessage`・`sqs:GetQueueAttributes`**（キューの側のポリシーは不要）。
- **SNS → SQS** に必要なのは、**キューのリソースベースのポリシー**（`sns.amazonaws.com` に `sqs:SendMessage`）。「だれの権限か」（アイデンティティベース／リソースベース）を区別する。
- **最小権限**：管理ポリシー（`Resource: *`）より、**特定のリソースの ARN** に絞ったポリシーがよい。
- メールの購読は、**受け取る人の確認（オプトイン）** が必要。

[← 06 SNS で通知とファンアウト](06-sns-fanout.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)
