# 07 答え合わせ：同じ構成をコードで作る（CDK）

[← 06 TTL・ストリーム・PITR](06-ttl-streams-pitr.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)

## この章のゴール

- `infra/` の CDK のコード ①〜⑨ を読み、コンソールで作ったものとの **対応** がわかる
- `cdk synth` で、キー・インデックス・TTL・ストリームがテンプレートになっていることを確かめた
- CDK でデプロイし、同じ動きをすることを確かめた

---

## 1. CDK とは

**AWS CDK（Cloud Development Kit）** は、AWS の構成を **プログラム（この教材では TypeScript）** で書く道具です。`cdk synth` で **CloudFormation のテンプレート** に変換し、`cdk deploy` でその通りにリソースを作ります。このように構成をコードで管理することを **Infrastructure as Code（IaC）** と呼びます。

03〜06 章では、テーブルを作ってから GSI・TTL・ストリーム・PITR を 1 つずつ足しました。コードなら、**最初から全部入りの完成形** を、何度でも同じように作れます。

![コンソール編と CDK 版のちがい](../images/console-vs-cdk.svg)

## 2. 準備

Node.js 22 以上（`node --version`）と、02 章で設定した AWS CLI の認証情報を使います。

```bash
cd dynamodb-basics/infra
npm install
npx cdk bootstrap
```

`bootstrap` は、CDK が使う S3 バケットや IAM ロールを、アカウントとリージョンに 1 回だけ作る作業です。ほかの教材で実行済みなら、もう一度実行しても問題ありません。

## 3. コードを読む

`infra/lib/dynamodb-basics-stack.ts` を開き、番号ごとに読みましょう。

### ① 共通の設定：名前の先頭とタグ

```ts
const project = 'dynamodb-basics';
Tags.of(this).add('Project', project);
```

名前の先頭を `dynamodb-basics-` にしたので、コンソール編の `kotori-*` と並べて置けます。

### ② 注文テーブル：キーとキャパシティーモード

```ts
const orders = new dynamodb.TableV2(this, 'Orders', {
  tableName: `${project}-orders`,
  partitionKey: { name: 'customerId', type: dynamodb.AttributeType.STRING },
  sortKey: { name: 'orderId', type: dynamodb.AttributeType.STRING },
  billing: dynamodb.Billing.onDemand(),
```

03 章の「テーブルの作成」の画面と同じ内容です。`status` などのキー以外の属性は、コードにも出てきません。

### ③ LSI

```ts
localSecondaryIndexes: [{
  indexName: 'customerId-amount-index',
  sortKey: { name: 'amount', type: dynamodb.AttributeType.NUMBER },
  projectionType: dynamodb.ProjectionType.ALL,
}],
```

パーティションキーを書く場所がないことに注目しましょう。**LSI のパーティションキーは、テーブルと同じ** だからです。

### ④ GSI

```ts
globalSecondaryIndexes: [{
  indexName: 'status-orderId-index',
  partitionKey: { name: 'status', type: dynamodb.AttributeType.STRING },
  sortKey: { name: 'orderId', type: dynamodb.AttributeType.STRING },
  projectionType: dynamodb.ProjectionType.INCLUDE,
  nonKeyAttributes: ['amount'],
}],
```

GSI は、パーティションキーも自分で決めます。`INCLUDE` と `nonKeyAttributes` が、04 章の「指定した属性のみ」です。

### ⑤ TTL・ストリーム・PITR

```ts
timeToLiveAttribute: 'expiresAt',
dynamoStream: dynamodb.StreamViewType.NEW_AND_OLD_IMAGES,
pointInTimeRecoverySpecification: { pointInTimeRecoveryEnabled: true, recoveryPeriodInDays: props.pitrDays },
removalPolicy: RemovalPolicy.DESTROY,
```

06 章で 3 つの画面に分かれていた設定が、並んで書けます。`pitrDays` は `cdk.json` の値（既定は 7）です。

> [!WARNING]
> `RemovalPolicy.DESTROY` は、`cdk destroy` で **データごと消す** 設定で、**学習用** です。本番のテーブルは `RETAIN`（残す）にし、`deletionProtection: true`（削除保護）も付けます。

### ⑥ 商品テーブル

パーティションキー `productId` だけの、簡単なテーブルです。

### ⑦ ストリームを受け取る Lambda 関数

06 章で貼り付けたのと **同じファイル**（`lambda/order_stream/app.py`）を、そのままアップロードします。ロググループも自分で作り、**保持期間を 1 週間** にしています。コンソール編のロググループは、「失効しない」で自動で作られています。

### ⑧ トリガー

```ts
orderStream.addEventSource(new lambdaEventSources.DynamoEventSource(orders, {
  startingPosition: lambda.StartingPosition.TRIM_HORIZON,
  batchSize: 10,
  retryAttempts: 3,
  reportBatchItemFailures: true,
}));
```

これを書くだけで、CDK が実行ロールに `dynamodb:GetRecords` などの権限を付けます。しかも、対象は **このテーブルのストリームだけ** です。

### ⑨ 出力

動作確認に使うテーブル名とコマンドが、デプロイの最後に表示されます。

## 4. synth でテンプレートを見る

```bash
npx cdk synth
```

次のものを探してみましょう。

- `AWS::DynamoDB::GlobalTable` の `KeySchema`・`LocalSecondaryIndexes`・`GlobalSecondaryIndexes`
- `TimeToLiveSpecification`・`StreamSpecification`・`PointInTimeRecoverySpecification`
- `AWS::Lambda::EventSourceMapping` の `MaximumRetryAttempts: 3` と `FunctionResponseTypes`
- `AWS::IAM::Policy` の `Resource`（このテーブルの `StreamArn` だけ）

> [!NOTE]
> - `TableV2` は、テンプレートでは **`AWS::DynamoDB::GlobalTable`** になります。`Replicas` が東京だけなので、**ふつうの 1 リージョンのテーブル** です。あとでリージョンを足しやすい書き方になっています。
> - `cdk synth` は、AWS の認証情報なしでも動きます。

## 5. デプロイして確かめる

```bash
npx cdk deploy
```

IAM の変更の確認が表示されたら、内容を見て `y` を入力します。数分で終わります。次に、`tools` フォルダで、出力されたコマンドを実行します。

```bash
python load_orders.py --table dynamodb-basics-orders --products-table dynamodb-basics-products
python compare_query_scan.py --table dynamodb-basics-orders
```

1. 書き込みの消費が、03 章の「1 件あたり 2.0」から **3.0**（計算上の目安）に増えます。最初から **GSI がある** ので、テーブル・LSI・GSI の 3 か所に書くためです。
2. 読み込みの消費は、04 章とほぼ同じになります。
3. ロググループ `/aws/lambda/dynamodb-basics-order-stream` に、3,000 件の「新しい項目」が、バッチに分かれて記録されます。

## 6. 対応表：コンソールで作ったもの ⇔ CDK

| コンソール編（03〜06 章） | CDK | 違い |
|---|---|---|
| `kotori-orders` のキーとモード | ② | 同じ |
| LSI `customerId-amount-index` | ③ | 同じ（どちらも作成時） |
| GSI `status-orderId-index` | ④ | CDK は最初からある |
| TTL・ストリーム・PITR | ⑤ | 1 か所に並べて書く |
| `kotori-products` | ⑥ | 同じ |
| `kotori-order-stream` | ⑦ | 同じコード。ログの保持は 1 週間 |
| `AWSLambdaDynamoDBExecutionRole` | ⑧（自動） | CDK は **このストリームだけ** に絞る |
| `kotori-lab-provisioned`・`kotori-orders-restored` | なし | 実験用なので作らない |

---

## ✅ チェックリスト

- [ ] コードの ①〜⑨ と、コンソールの操作の対応がわかる
- [ ] テンプレートで `LocalSecondaryIndexes` と `GlobalSecondaryIndexes` を見つけた
- [ ] CDK が付けた権限が、06 章の管理ポリシーより狭いことを確かめた
- [ ] `npx cdk deploy` が成功し、データを入れて比べられた

## 💡 考えてみよう

- コードで `sortKey` の `orderId` を `orderDate` に変えて `cdk deploy` すると、何が起きるでしょうか。
- `billing` を `Billing.provisioned(...)` に変えた場合は、どうでしょうか。

<details>
<summary>解答例</summary>

- テーブルのキーは、**あとから変えられません**。CloudFormation は **新しいテーブルに置き換え** ようとします。この教材のように名前を固定していると、同じ名前のテーブルが作れずに **失敗** します。仮に名前を変えて成功しても、**データは引き継がれません**。キーの設計が最初に大事なのは、このためです。変えたいときは、新しいテーブルを作ってデータを移します。
- キャパシティーモードは、テーブルを作り直さずに **切り替えられます**（データも残ります）。GSI の読み込みキャパシティーも、合わせて考える必要があります。

</details>

## 📝 SAA 試験のポイント

- **CloudFormation**（とその上の CDK）で、同じ環境を何度でも・別のリージョンにも作れる。
- テーブルの **キーと LSI はあとから変えられない**。**GSI・TTL・ストリーム・PITR・キャパシティーモード** は変えられる。
- 大事なデータのリソースには、**削除保護** と **DeletionPolicy: Retain**。
- Lambda がストリームを読む権限は、**実行ロール** に付ける（`dynamodb:GetRecords`・`GetShardIterator`・`DescribeStream`・`ListStreams`）。

[← 06 TTL・ストリーム・PITR](06-ttl-streams-pitr.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)
