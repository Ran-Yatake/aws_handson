# 07 答え合わせ：同じ構成をコードで作る（CDK）

[← 06 設計で減らす](06-redesign.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)

## この章のゴール

- `infra/` の CDK のコード ①〜⑨ を読み、コンソールで作ったものとの **対応** がわかる
- **「無駄を作らない設定」** を、コードに最初から書く方法を知る
- `cdk synth` でテンプレートを確かめ、デプロイして停止スケジュールの動きを確かめた

---

## 1. CDK で書くと、コストの面で何がうれしいか

**AWS CDK（Cloud Development Kit）** は、AWS の構成をプログラム（ここでは TypeScript）で書く道具です。`cdk deploy` で **CloudFormation** がリソースを作ります。

| | コンソール | CDK |
|---|---|---|
| タグ | 1 つずつ手で付ける（忘れやすい） | **1 か所に書けば、全部に付く** |
| ログの保持期間 | あとから直す | 最初から 1 週間 |
| 消すとき | 1 つずつ。**消し忘れが無駄になる** | `cdk destroy` でまとめて |
| 設計の見直し | 画面を見て回る | コードのレビューで気づける |

![コンソール編と CDK 版のちがい](../images/console-vs-cdk.svg)

CDK 版の名前は `cost-optimization-basics-` で始まり、`AutoStop` タグの値も `cdk` と別なので、コンソール編のものと **同じアカウントに並べて** 置けます。

## 2. 準備

Node.js 22 以上を入れ、`infra` フォルダでパッケージを入れます。

```bash
cd cost-optimization-basics/infra
npm install
npx cdk bootstrap
```

`cdk bootstrap` は、アカウントとリージョンに 1 回だけ必要な準備です。ほかの教材で済ませていれば、もう一度実行しても問題ありません。

## 3. コードを読む

| ファイル | 役割 |
|---|---|
| `infra/cdk.json` | 設定値（通知先・予算額・止める時刻・実験用の EC2 を作るか） |
| `infra/bin/app.ts` | 設定を読み、スタックを作る |
| `infra/lib/cost-optimization-basics-stack.ts` | 本体。①〜⑨ の番号のコメントがある |
| `lambda/ec2_scheduler/app.py` | 06 章で貼り付けたのと **同じファイル** |

### ① 共通のタグ

```ts
Tags.of(this).add('Project', project);
Tags.of(this).add('Environment', 'dev');
Tags.of(this).add('System', 'tracking');
```

スタックの中の、タグを付けられるリソース全部に付きます。03 章の **コスト配分タグ** の付け忘れを防げます。

### ② 停止・開始をする Lambda 関数

ロググループを **明示的に作り**、`retention: ONE_WEEK` を指定しています。関数に任せると、**失効しない** ロググループが自動で作られるからです。`architecture: ARM_64` で、Lambda も Graviton で動かします。

### ③ 権限

```ts
conditions: { StringEquals: { 'aws:ResourceTag/AutoStop': autoStopValue } },
```

06 章の `policy.json` と同じ考え方です。`ec2:DescribeInstances` は、リソースを絞れない API なので `*` にしています。

### ④ EventBridge Scheduler

```ts
schedule: scheduler.ScheduleExpression.cron({
  minute: '0', hour: String(job.hour), weekDay: job.weekDay, timeZone: TimeZone.ASIA_TOKYO,
}),
```

`timeZone` を書かないと **UTC** になり、20 時のつもりが日本時間の翌朝 5 時になってしまいます。Scheduler が Lambda を呼ぶための **実行ロール** は、`LambdaInvoke` が自動で作ります。`maxEventAge` は、遅れすぎた指示を捨てるための設定です。

### ⑤ VPC

`natGateways: 0` で NAT ゲートウェイを作らず、`gatewayEndpoints` で **S3 ゲートウェイエンドポイント**（追加料金なし）を付けています。サブネットは、インターネットへの経路がない `PRIVATE_ISOLATED` です。

### ⑥ 試すための EC2

**t4g.micro（Graviton）**・**gp3**・**終了時に EBS も削除**・**パブリック IPv4 なし** という、06 章で学んだ選択を最初から入れています。`AutoStop=cdk` のタグを付けます。サーバーにはつなぎません。`createDemoInstance` を `false` にすると作られません。

### ⑦ S3 のライフサイクルルール

```ts
transitions: [
  { storageClass: s3.StorageClass.INFREQUENT_ACCESS, transitionAfter: Duration.days(30) },
  { storageClass: s3.StorageClass.GLACIER_INSTANT_RETRIEVAL, transitionAfter: Duration.days(90) },
],
```

`slips/` で始まるオブジェクトを、30 日で Standard-IA、90 日で Glacier Instant Retrieval に移し、7 年で消します（架空の保管ルール）。`abortIncompleteMultipartUploadAfter` は、**途中で失敗したアップロードの残り** を消す設定です。一覧に見えないのに課金されるので、入れておくと安心です。

> [!NOTE]
> このバケットは **空のまま** 使います。オブジェクトを入れると、`cdk destroy` でバケットを消せなくなります（中身を消してから、もう一度実行します）。

### ⑧ 予算

`notifyEmail` を指定したときだけ、**実績 80%** と **予測 100%** で通知する予算を作ります。L2 がないので、CloudFormation をそのまま表す **L1**（`CfnBudget`）を使っています。

> [!NOTE]
> **コスト異常検出のモニターは、CDK では作っていません**。サービスを見張るモニターは 1 アカウントに 1 つまでで、Cost Explorer を有効にすると自動で作られるので、ぶつかるからです。**Savings Plans の購入も、コードには入れません**。

### ⑨ 出力

Lambda の関数名・インスタンスの ID・バケット名を表示します。

## 4. synth でテンプレートを見る

```bash
npx cdk synth
```

次のものを探しましょう（`cdk synth` は、AWS の認証情報がなくても動きます）。

- `AWS::Scheduler::Schedule` の `ScheduleExpression: cron(0 20 ? * * *)` と `ScheduleExpressionTimezone: Asia/Tokyo`
- `AWS::IAM::Policy` の `Condition`
- `AWS::EC2::Instance` の `InstanceType: t4g.micro`、`VolumeType: gp3`、`DeleteOnTermination: true`
- `AWS::Logs::LogGroup` の `RetentionInDays: 7`
- `AWS::S3::Bucket` の `LifecycleConfiguration`

## 5. デプロイする

> [!WARNING]
> **t4g.micro が 1 台動き、時間課金が始まります**（1 時間あたり約 0.011 USD ＋ EBS。執筆時点）。確かめたら、08 章の `cdk destroy` まで行ってください。

```bash
npx cdk deploy
```

予算も作るときは、自分のアドレスを指定します（`cdk.json` には書かないでください）。

```bash
npx cdk deploy -c notifyEmail=you@example.com
```

確認（`y/n`）が出たら、IAM の変更の内容を見て `y` を入力します。終わると、次のように表示されます。

```text
Outputs:
CostOptimizationBasicsStack.DemoInstanceId = i-0123456789abcdef0
CostOptimizationBasicsStack.SchedulerFunctionName = cost-optimization-basics-ec2-scheduler
CostOptimizationBasicsStack.SlipBucketName = costoptimizationbasicsstack-slipbucket...
```

## 6. 動作を確かめる

1. **Lambda** → `cost-optimization-basics-ec2-scheduler` → **テスト** で `{"action": "stop"}` を実行します。
2. **EC2** の画面で、`cost-optimization-basics-dev` が **停止** することを確かめます。コンソール編の `hayabusa-dev-1` が残っていても、そちらは変わりません（タグの値が違うため）。
3. **EventBridge** → **スケジュール** で、`cost-optimization-basics-stop` と `cost-optimization-basics-start` の **次の実行日時** を見ます。
4. **S3** のバケットの **管理** タブで、ライフサイクルルールを見ます。

## 7. 対応表：コンソールで作ったもの ⇔ CDK

| コンソール編 | CDK | 違い |
|---|---|---|
| タグを 1 つずつ（05・06 章） | ① `Tags.of(this).add` | CDK は全リソースに付く |
| `hayabusa-ec2-scheduler` | ② `lambda.Function` | 同じコード。ログの保持期間は最初から 1 週間 |
| インラインポリシー `hayabusa-ec2-stop-start` | ③ `addToRolePolicy` | タグの値が `true` か `cdk` か |
| `hayabusa-stop-night`・`hayabusa-start-morning` | ④ `scheduler.Schedule` × 2 | 同じ時刻 |
| デフォルト VPC | ⑤ 専用の VPC ＋ S3 ゲートウェイエンドポイント | NAT なし |
| `hayabusa-dev-1`（gp2 → gp3） | ⑥ `ec2.Instance` | 最初から gp3 |
| `hayabusa-prod-1` | ― | 比べるためのものなので作らない |
| （計算だけ） | ⑦ `s3.Bucket` のライフサイクル | CDK だけ |
| `study-monthly`（02 章） | ⑧ `CfnBudget`（任意） | 確認メールは、どちらも手で開く |
| コスト配分タグの有効化・異常検出 | ― | 画面で行う |

---

## ✅ チェックリスト

- [ ] コードの ①〜⑨ と、コンソールの操作の対応がわかる
- [ ] `cdk synth` で、スケジュール・Condition・gp3・保持期間を見つけた
- [ ] デプロイして、CDK 版のインスタンスだけが止まるのを確かめた
- [ ] このあと `cdk destroy` を行うつもりでいる

## 💡 考えてみよう

- `stopHour` を `19` に変えて `cdk deploy` すると、何が変わりますか。
- チームの全員が CDK を使うとき、「gp2 を使わない」「ログの保持期間を必ず付ける」を、どうすれば守れるでしょうか。

<details>
<summary>解答例</summary>

- EventBridge Scheduler の停止のスケジュールの **cron 式だけ** が `cron(0 19 ? * * *)` に更新されます。ほかのリソースは変わりません。`npx cdk diff` で、デプロイの前に違いを確かめられます。
- コードのレビューで見るほか、**CDK の Aspects** で「gp2 が使われていたらエラーにする」ような検査を全体にかけられます。**cdk-nag**・**CloudFormation Guard** などのツールや、作られた後を見張る **AWS Config** のルールも使えます。

</details>

## 📝 SAA 試験のポイント

- **CloudFormation／CDK** で作ったものは、**スタックを消せばまとめて消える**。検証環境の消し忘れを防ぐ方法として問われる。
- **タグをスタック単位で付ける** と、コスト配分が正確になる。
- **S3 ライフサイクル** で、クラスの移行・期限切れの削除・**不完全なマルチパートアップロードの削除** ができる。
- EventBridge **Scheduler** はタイムゾーンを指定できる。EventBridge **ルール** の cron は UTC。

[← 06 設計で減らす](06-redesign.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)
