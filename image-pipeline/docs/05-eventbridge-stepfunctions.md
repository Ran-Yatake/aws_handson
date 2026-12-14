# 05 EventBridge と Step Functions の基本

[← 04 署名付き URL](04-presigned-upload.md) ｜ [目次](../README.md) ｜ [次へ：06 Rekognition と人の確認 →](06-rekognition-callback.md)

## この章のゴール

- S3 のイベントを **EventBridge** で受け取る方法と、**S3 のイベント通知**（直接 Lambda）との違いを説明できる
- Step Functions の **標準ワークフロー** と **Express ワークフロー** の違いを説明できる
- **JSONata** で書かれた状態（`Arguments`・`Output`・`Assign`）を読める
- **Workflow Studio** でワークフローを眺め、**実行履歴のイベント** から何が起きたかを読める

---

## 1. S3 のイベントを受け取る 2 つの方法

S3 にファイルが置かれたことを知る方法は、大きく 2 つあります。

![S3 のイベント通知と EventBridge](../images/s3-eventbridge.svg)

| | S3 のイベント通知 | S3 → EventBridge（この教材） |
|---|---|---|
| 設定する場所 | バケットの **イベント通知** に、送り先ごとに設定 | バケットで **EventBridge への送信をオン** にし、条件は **EventBridge のルール** に書く |
| 送り先 | Lambda・SQS・SNS の 3 種類 | Step Functions・Lambda・SQS・API など **20 種類以上**。1 つのルールに **複数** のターゲット |
| 絞り込み | プレフィックスとサフィックス（`.jpg` など）だけ | オブジェクトの大きさ・キー・バケット名など、イベントのどの項目でも（数値の範囲・前方一致など） |
| 同じ条件の重複 | 同じイベントの種類で、重なるプレフィックスを複数の送り先に設定できない | ルールを増やすだけ。ほかのチームのルールとぶつからない |
| 再試行と DLQ | 送り先のサービスに任せる | ターゲットごとに **再試行** と **DLQ** を設定できる |
| 届くまでの時間 | 速い | 少し遅れることがある（ふつうは数秒以内） |

この教材では、ワークフロー（Step Functions）を **直接** 起動したいこと、ターゲットごとに再試行と DLQ を付けたいこと、あとから受け取る側を足しやすいことから、**EventBridge** を使います。

> [!NOTE]
> S3 のイベント通知から直接 Step Functions を起動することはできません（Lambda を 1 つはさむ必要があります）。EventBridge なら、ルールのターゲットに **ステートマシンを直接** 指定できます。

## 2. EventBridge のイベントとルール

S3 が EventBridge に送るイベントは、次のような JSON です（一部を省略しています）。

```json
{
  "version": "0",
  "id": "17793124-05d4-b198-2fde-7ededc63b103",
  "detail-type": "Object Created",
  "source": "aws.s3",
  "account": "xxxxxxxxxxxx",
  "time": "2026-12-09T01:02:03Z",
  "region": "ap-northeast-1",
  "detail": {
    "bucket": { "name": "imagepipelinestack-imagebucket..." },
    "object": { "key": "uploads/1765265000000-1a2b3c4d.jpg", "size": 45694, "etag": "..." },
    "request-id": "...",
    "reason": "PostObject"
  }
}
```

03 章の ⑩ のルールは、`source`・`detail-type`・`detail.bucket.name`・`detail.object.key`（`uploads/` で始まる）が **すべて合う** ときだけ、このイベントをそのまま **ステートマシンの入力** として渡します。`reason` が `PostObject` になっているのは、04 章の POST ポリシーでアップロードしたからです。

> [!TIP]
> コンソールの **EventBridge** → **開発者リソース** → **サンドボックス** で、イベントの JSON とイベントパターンを貼り付けると、**合うかどうか** を試せます。`uploads/` を `thumbnails/` に変えたイベントで試してみましょう。

## 3. Step Functions：標準と Express

**AWS Step Functions** は、いくつもの処理（**状態**、state）をつないだ **ワークフロー**（ステートマシン）を動かすサービスです。ワークフローには 2 つのタイプがあります。

| | 標準（Standard、この教材） | Express |
|---|---|---|
| 実行できる時間 | **最大 1 年** | 最大 5 分 |
| 実行の回数 | 「ちょうど 1 回」（同じ状態を勝手に 2 回実行しない） | 「少なくとも 1 回」（非同期のとき） |
| 実行の履歴 | **コンソールで 90 日間見られる**（入出力まで） | CloudWatch Logs に出す（設定が必要） |
| 料金 | **状態遷移の数** | 実行の回数・時間・メモリ |
| コールバック（`.waitForTaskToken`）・`.sync` | **使える** | 使えない |
| 向いている場面 | 人の確認を待つ・長い処理・1 回ずつ確実に | IoT のデータなど、大量で短い処理 |

この教材は、**人の確認を待つ（コールバック）** ので **標準** を使います。

## 4. ワークフローの全体

![ワークフローの全体](../images/workflow.svg)

| 番号 | 状態 | 種類 | やること |
|---|---|---|---|
| ⑥ | `Prepare` | Pass | イベントから、バケット名・キー・画像 ID を取り出して **変数** に入れる |
| ⑥ | `ClaimImage` | Task（DynamoDB） | 「アップロード待ち」なら「処理中」に変える。違えば `AlreadyHandled` で終わる |
| ⑥ | `LoadRules` | Task（DynamoDB） | 判定ルール（しきい値・要確認ラベル）を読む |
| ⑦ | `Analyze` | **Parallel** | サムネイル（Lambda）・不適切な画像の判定・ラベル（Rekognition）を **同時に** 行う |
| ⑧ | `Evaluate` → `Decide` | Pass → **Choice** | 結果で、公開 / 確認待ち / 自動で非公開 に分ける（06 章） |
| ⑧ | `RequestReview` → `NotifyAdmin` → `WaitForReview` | Task | 管理者に知らせて、**承認 / 却下を待つ**（06 章） |
| ⑧ | `Publish` → `NotifyPublished` | Task | 公開にして、SNS に流す |
| ⑨ | `DeleteThumbnail` → `MarkFailed` → `NotifyFailed` → `Failed` | Task → Fail | **失敗したときの後始末**（07 章） |

Lambda を使っているのは **サムネイルの作成だけ** です。DynamoDB・Rekognition・S3・SNS は、Step Functions から **直接** 呼んでいます（**SDK 統合**・**最適化された統合**、06 章）。

## 5. JSONata で書く理由

Step Functions の状態の入出力は、**JSONPath** か **JSONata** のどちらかで書きます。この教材では **JSONata** を使います。

| | JSONPath（以前からの書き方） | JSONata（この教材） |
|---|---|---|
| 入力の選び方 | `InputPath`・`Parameters`（`"key.$": "$.detail"`） | `Arguments`（`"{% $states.input.detail %}"`） |
| 結果の扱い | `ResultSelector`・`ResultPath`・`OutputPath` の 3 段階 | `Output` の 1 つ |
| 計算 | `States.Format` などの組み込み関数（種類が少ない） | 文字列の連結・条件式・`$max`・`$count`・`$map` など |
| Choice の条件 | `Variable` + `NumericGreaterThanEquals` などの演算子 | `Condition: "{% $x >= 50 %}"` |
| 変数 | `Assign` で使える（2024 年から） | `Assign` で使える |

選んだ理由は次のとおりです。

- 入出力を決めるフィールドが **少なく**（`Arguments`・`Output`・`Assign`）、データの流れを追いやすい
- **変数（`Assign`）** に入れた値は、後の状態から `$名前` で読めるので、Parallel の結果を何段も受け渡さなくてよい
- AWS は、新しいワークフローには JSONata を勧めています。**Workflow Studio** で新しく作るときの既定も JSONata です
- CDK の L2 にも、`sfn.Pass.jsonata()`・`tasks.LambdaInvoke.jsonata()` のような **JSONata 用のメソッド** があります

> [!NOTE]
> インターネットの記事や、少し前の公式のサンプルは、JSONPath（`"Parameters": {"key.$": "$.xxx"}`）で書かれていることが多いです。1 つのステートマシンの中で、状態ごとに `QueryLanguage` を変えて混ぜることもできます。

### JSONata の書き方の基本

- `{% ... %}` で囲んだ文字列が、JSONata の式になります。
- `$states.input`：この状態への **入力**
- `$states.result`：Task の **結果**（`Output`・`Assign` の中で使う）
- `$states.context`：実行の情報（実行の ID・状態に入った時刻・**タスクトークン** など）
- `$states.errorOutput`：Catch で受けた **エラー**（07 章）
- `$名前`：`Assign` で入れた **変数**

## 6. コードを読む（⑥・⑦）

`infra/lib/workflow.ts` を開きます。

### ⑥ Prepare：イベントから値を取り出す

```typescript
const prepare = sfn.Pass.jsonata(this, 'Prepare', {
  assign: {
    bucket: '{% $states.input.detail.bucket.name %}',
    key: '{% $states.input.detail.object.key %}',
    // uploads/<imageId>.jpg → <imageId>
    imageId: "{% $substringBefore($substringAfter($states.input.detail.object.key, 'uploads/'), '.') %}",
  },
});
```

`assign` で、`$bucket`・`$key`・`$imageId` という **変数** を作ります。この先のすべての状態から読めます。

### ⑥ ClaimImage：条件付きで「処理中」にする

```typescript
const claim = tasks.DynamoUpdateItem.jsonata(this, 'ClaimImage', {
  table,
  key: imageKey,   // pk = "IMG#" & $imageId, sk = "META"
  updateExpression: 'SET #status = :processing, executionArn = :exec, ... REMOVE expiresAt',
  conditionExpression: '#status = :waiting',   // WAITING_UPLOAD のときだけ
  ...
  returnValues: tasks.DynamoReturnValues.ALL_NEW,
  assign: { testMode: ..., title: '{% $states.result.Attributes.title.S %}', ... },
});
claim.addCatch(alreadyHandled, { errors: ['DynamoDB.ConditionalCheckFailedException'] });
```

- `DynamoUpdateItem` は、Step Functions の **最適化された統合**（`arn:aws:states:::dynamodb:updateItem`）です。Lambda を書かずに DynamoDB を更新できます。
- DynamoDB の値は `{"S": "文字列"}` のような **型付きの形** で返ってくるので、`Attributes.title.S` のように読みます。
- 条件に合わない（すでに処理中・処理済み・項目がない）ときは `DynamoDB.ConditionalCheckFailedException` というエラーになり、Catch で `AlreadyHandled`（成功）に進みます。これが **二重起動の防止** です（07 章）。

### ⑦ Analyze：3 つを同時に行う

```typescript
const analyze = sfn.Parallel.jsonata(this, 'Analyze', {
  // 結果は枝の順番どおりの配列になる: [サムネイル, 判定, ラベル]
  assign: {
    thumb: '{% $states.result[0] %}',
    moderation: '{% $states.result[1] %}',
    labels: '{% $states.result[2] %}',
  },
});
analyze.branch(makeThumbnail).branch(detectModeration).branch(detectLabels);
```

- **Parallel** は、すべての枝（branch）が終わるまで待ちます。**どれか 1 つでも失敗すると、Parallel 全体が失敗** します（ほかの枝は止められます）。
- 結果は **枝の順番の配列** なので、`$states.result[0]` のように取り出して変数に入れます。

サムネイルの Lambda を呼ぶ部分は、次のとおりです。

```typescript
const makeThumbnail = tasks.LambdaInvoke.jsonata(this, 'MakeThumbnail', {
  lambdaFunction: thumbnailFn,
  payload: sfn.TaskInput.fromObject({
    bucket: '{% $bucket %}', key: '{% $key %}', imageId: '{% $imageId %}', ...
  }),
  outputs: '{% $states.result.Payload %}',   // Lambda の戻り値だけを取り出す
});
```

`lambda/thumbnail/app.py` は、S3 から画像を読み、Pillow で 320 px のサムネイルを作って `thumbnails/<画像 ID>.jpg` に置き、`{"thumbKey", "width", "height", "format"}` を返します。

## 7. Workflow Studio で眺める

コンソールで、ワークフローを図で見てみましょう。

1. **Step Functions** → **ステートマシン** → `image-pipeline-workflow` を開きます。
2. **編集** を押すと、**Workflow Studio** が開きます。
3. **デザイン** モードで、状態をクリックすると、右の欄に **引数と出力**（Arguments・Output）・**変数**（Assign）・**エラー処理**（Retry・Catch）が表示されます。
   - `Analyze` の 3 本の枝
   - `Decide` の 3 つの分かれ道（条件の式）
   - 多くの状態から `DeleteThumbnail` に伸びる **Catch** の線
4. **コード** モードに切り替えると、CDK が作った **ASL（Amazon States Language）** の JSON が見られます。`"QueryLanguage": "JSONata"` を探してみましょう。

> [!WARNING]
> Workflow Studio で変更して **保存しない** でください。CDK で作ったリソースをコンソールで変えると、コードと実際の状態がずれます（**ドリフト**）。次に `cdk deploy` したときに、コンソールでの変更は上書きされます。見終わったら **キャンセル** で閉じます。

## 8. 実行履歴を読む

04 章で投稿した画像の実行を見てみましょう。

1. `image-pipeline-workflow` の **実行** タブで、状態が **成功** の実行を 1 つ開きます。
2. **グラフビュー**：通った状態が緑になっています。状態をクリックすると、その状態の **入力・出力・変数** が見られます。
   - `Prepare` の **変数** に `imageId` があること
   - `Analyze` の出力が `[{サムネイル}, {判定}, [ラベル]]` の配列であること
3. **テーブルビュー**（または **イベント**）：実行の中で起きたことが、時間の順に並んでいます。

| イベント | 意味 |
|---|---|
| `ExecutionStarted` | 実行が始まった（入力 = EventBridge のイベント） |
| `PassStateEntered` / `PassStateExited` | Pass の状態に入った / 出た |
| `TaskStateEntered` | Task の状態に入った |
| `TaskScheduled` → `TaskStarted` → `TaskSucceeded` | サービスの API を呼んだ → 始まった → 成功した（結果が入っている） |
| `ParallelStateEntered` → `ParallelStateStarted` → … → `ParallelStateSucceeded` | Parallel の枝が始まり、すべて終わった |
| `ChoiceStateEntered` / `ChoiceStateExited` | 分かれ道で、どちらに進んだか |
| `ExecutionSucceeded` | 実行が成功で終わった |

> [!TIP]
> イベントの **経過時間**（Elapsed time）を見ると、どこに時間がかかっているかが分かります。サムネイル（Lambda）と Rekognition は **同じ時刻に始まっている** ことを確かめましょう。Lambda の初回は **コールドスタート** で 1〜2 秒ほど余分にかかります。

失敗したときの読み方は、07 章でくわしく扱います。

---

## ✅ チェックリスト

- [ ] S3 のイベント通知と EventBridge の違いを 2 つ以上説明できる
- [ ] 標準ワークフローを選んだ理由を説明できる
- [ ] `$states.input`・`$states.result`・`$変数` の違いを説明できる
- [ ] Workflow Studio で、Parallel の 3 本の枝と Catch の線を確認した（保存はしていない）
- [ ] 実行履歴で、Parallel の 3 つの枝が同時に始まっていることを確かめた

## 💡 考えてみよう

- Parallel の 3 つの枝を、順番に（直列に）並べると、何が変わるでしょうか？ 良い点はあるでしょうか？
- ワークフローの最初で「アップロード待ちのときだけ処理中にする」をしないと、どんなときに困るでしょうか？

<details>
<summary>解答例</summary>

- 全体の時間が、3 つの処理の時間の **合計** になります（並列なら、いちばん遅いものの時間）。一方で、「先にサムネイルを作り、画像として開けなければ Rekognition を呼ばない」ようにすれば、壊れた画像で Rekognition を呼ぶ **費用と時間を節約** できます。どちらを優先するかは、失敗する画像の多さや、待ち時間の大切さで決めます。
- 同じ画像のイベントが 2 回届いたとき（EventBridge は「少なくとも 1 回」届ける）に、2 つの実行が同時に動き、Rekognition に 2 回費用がかかったり、通知が 2 回届いたりします。API を通さずにだれかが直接置いたファイル（判定のルールを通っていないもの）まで、処理して公開してしまうおそれもあります（07 章で `replay.py` と `direct-put` で確かめます）。

</details>

[← 04 署名付き URL](04-presigned-upload.md) ｜ [目次](../README.md) ｜ [次へ：06 Rekognition と人の確認 →](06-rekognition-callback.md)
