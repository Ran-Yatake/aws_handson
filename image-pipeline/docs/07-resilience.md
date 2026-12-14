# 07 失敗に強くする（Retry・Catch・DLQ・冪等性）と通知

[← 06 Rekognition と人の確認](06-rekognition-callback.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)

## この章のゴール

- **やり直せば直るエラー** と **やり直しても直らないエラー** を分けて、Retry と Catch を使い分けられる
- **指数バックオフ** と **ゆらぎ（ジッター）** の意味を説明できる
- 失敗したときの **補償処理**（途中で作ったものを消す・状態を「失敗」にする）を体験する
- **冪等性**（同じ処理が 2 回動いても結果が同じ）を確かめる
- **SNS → SQS のファンアウト**、**DLQ** と **redrive** を体験する
- 失敗した実行の **実行履歴** から原因を読める

---

## 1. エラーには 2 種類ある

| | 一時的なエラー | ずっと続くエラー |
|---|---|---|
| 例 | 相手のサービスが混んでいる（スロットリング）・ネットワークの瞬断・Lambda の一時的な不調 | 画像が壊れている・大きすぎる・プログラムのバグ・権限がない |
| やり直すと | **直ることが多い** | **何回やっても同じ** |
| 対応 | **Retry**（少し待ってやり直す） | **Catch**（あきらめて後始末をする） |

やり直しても直らないエラーを何回も Retry すると、時間と費用のむだになります。この教材のサムネイルの Lambda は、エラーの **種類（例外のクラス名）** を分けています（`lambda/thumbnail/app.py`）。

| エラー名 | 意味 | Retry する？ |
|---|---|---|
| `TransientError` | 一時的なエラー（学習用の `flaky` モード） | **する** |
| `Lambda.ServiceException` など | Lambda のサービス側の一時的なエラー | **する** |
| `InvalidImage` | 画像として読めない | しない → Catch |
| `ImageTooLarge` | 画素数が上限を超えている | しない → Catch |
| `SimulatedCrash` | 学習用：サムネイルを書いたあとで落ちる | しない → Catch |

> [!NOTE]
> Python の Lambda で例外が起きると、**例外のクラス名** が Step Functions のエラー名（`Error`）になり、メッセージなどが `Cause` に入ります。Retry と Catch は、この名前で **どのエラーを扱うか** を決めます。

## 2. Retry：指数バックオフでやり直す

![Retry と Catch](../images/retry-catch.svg)

`infra/lib/workflow.ts` の ⑦ を見てみましょう。

```typescript
makeThumbnail.addRetry({
  errors: ['TransientError', 'Lambda.ServiceException', 'Lambda.AWSLambdaException', 'Lambda.SdkClientException', 'Lambda.TooManyRequestsException'],
  interval: Duration.seconds(2),   // 最初は 2 秒待つ
  backoffRate: 2,                  // 待ち時間を 2 倍ずつ（2 秒 → 4 秒 → 8 秒）
  maxAttempts: 3,                  // 最大 3 回やり直す
  maxDelay: Duration.seconds(30),  // 待ち時間の上限
  jitterStrategy: sfn.JitterType.FULL,  // 待ち時間をランダムに短くする（ゆらぎ）
});
```

- **指数バックオフ**：やり直すたびに待ち時間を伸ばします。相手が混んでいるときに、すぐ何回もやり直すと、さらに混ませてしまうからです。
- **ジッター（ゆらぎ）**：`FULL` にすると、待ち時間を 0〜計算した時間の間でランダムにします。たくさんの実行が **同じ時刻に一斉にやり直す**（そしてまた一斉に失敗する）のを防ぎます。
- Rekognition の枝にも、`Rekognition.ThrottlingException` などに対する Retry を付けています。

### 体験：flaky（2 回だけ失敗する）

`tools` フォルダで実行します。

```bash
python scenarios.py flaky
```

```text
    0.2 秒  WAITING_UPLOAD
    1.4 秒  PROCESSING
   12.7 秒  PUBLISHED  labels=Mountain,Sky,...
```

いつもより時間がかかって、**公開** になりました。Step Functions のコンソールで実行を開き、`MakeThumbnail` を選んで **イベント** を見ると、`TaskFailed`（`TransientError`）が 2 回あり、そのあと `TaskSucceeded` になっています。それぞれの間が少しずつ空いていることも確かめましょう。

> [!TIP]
> サムネイルの Lambda は、`$states.context.State.RetryCount`（何回目のやり直しか）を入力で受け取り、`flaky` モードのときは 0 回目と 1 回目だけ失敗します。CloudWatch Logs の `/aws/lambda/image-pipeline-thumbnail` で、`retryCount=0`・`1`・`2` のログを見てみましょう。

## 3. Catch：あきらめて後始末をする（補償処理）

Retry しても直らないエラーや、Retry の対象でないエラーは、**Catch** で受け取り、別の状態に進めます。この教材では、ほとんどの Task と Parallel に、`States.ALL`（すべてのエラー）の Catch を付け、**後始末（補償処理）** に進めています（⑨）。

```typescript
const catchAll = { errors: ['States.ALL'], assign: { error: '{% $states.errorOutput %}' } };
for (const task of [loadRules, analyze, publish, ...]) {
  task.addCatch(deleteThumbnail, catchAll);
}
```

| 順番 | 状態 | やること |
|---|---|---|
| 1 | `DeleteThumbnail` | 途中で作った **サムネイルを消す**（S3 の `deleteObject` を SDK 統合で） |
| 2 | `MarkFailed` | 画像の状態を **FAILED** にし、エラーの名前と原因を残す |
| 3 | `NotifyFailed` | 管理者に **メールで知らせる**（SNS、`type=FAILED`） |
| 4 | `Failed` | 実行を **失敗** で終える（コンソールで赤く見える） |

**補償処理** は、「途中まで進んだ処理を、なかったことに近づける」ための処理です。データベースのトランザクションのように「全部まとめて取り消す」ことができない分散システムでは、**自分で後始末の手順を書く** 必要があります。

> [!NOTE]
> `DeleteThumbnail` は、サムネイルが **まだない** ときに実行しても、エラーになりません（S3 の削除は、ないものを消しても成功する）。何回実行しても結果が同じになるので、補償処理に向いています。

### 体験：crash（サムネイルを作ったあとで落ちる）

```bash
python scenarios.py crash
```

```text
    0.2 秒  WAITING_UPLOAD
    1.5 秒  PROCESSING
    6.1 秒  FAILED  error=SimulatedCrash
  S3 の thumbnails/1765267000000-cc33dd44.jpg: ない（補償処理で消えた）
```

サムネイルの Lambda は `thumbnails/` に書いてから失敗しましたが、`DeleteThumbnail` が消したので、S3 には残っていません。画面では **失敗**（赤）になります。`adminEmail` を設定した人には、**「[image-pipeline] 画像の処理に失敗しました」** のメールが届きます。

### 体験：壊れた画像・画素数が巨大な画像

```bash
python scenarios.py broken
python scenarios.py huge
```

どちらも **失敗** になります。`error=` に表示されるエラー名を見てみましょう。

| シナリオ | エラー名（どちらかになる） |
|---|---|
| `broken` | `InvalidImage`（サムネイル）または `Rekognition.InvalidImageFormatException` など（Rekognition） |
| `huge` | `ImageTooLarge`（サムネイル）または Rekognition のエラー |

Parallel では、**先に失敗した枝のエラー** が Parallel 全体のエラーになります。3 つの枝は同時に動くので、どちらが先に失敗するかは、そのときによって変わります。どちらでも「この画像は処理できない」という結論は同じです。

> [!WARNING]
> Parallel が失敗すると、まだ動いている枝は **止められます** が、Lambda がすでに S3 に書き込みを始めていた場合、**補償処理のあとで書き込みが終わる** ことがまれにあります。分散システムの「後始末」は、こうした順番の入れ替わりも考える必要があります。本番では、定期的に「どの画像の項目にも属さないサムネイル」を探して消す、などの対策を組み合わせます（09 章）。

## 4. 失敗した実行の履歴を読む

コンソールの **Step Functions** → `image-pipeline-workflow` → **実行** で、状態が **失敗** の実行（`crash` のもの）を開きます。

1. **グラフビュー**：`Analyze` が赤（またはオレンジ）、`DeleteThumbnail` → `MarkFailed` → `NotifyFailed` → `Failed` を通っています。
2. 実行の上の欄に、**エラー**（`SimulatedCrash`）と **原因**（Lambda が返したメッセージ）が表示されます。
3. **テーブルビュー** で、`TaskFailed` → `ParallelStateFailed` → `TaskStateEntered`（`DeleteThumbnail`）の順を確かめます。Catch で受け取った `$states.errorOutput`（`{"Error": ..., "Cause": ...}`）は、`DeleteThumbnail` の **変数** の `error` で見られます。
4. `MakeThumbnail` の行にある **Lambda のログ** へのリンクから、CloudWatch Logs のログに飛べます。

> [!TIP]
> 失敗したときは、**「どの状態で」「どのエラー名で」「原因（Cause）は何か」** の 3 つを最初に確かめましょう。Lambda のエラーなら、Cause に Python の例外のメッセージとスタックトレースが入っています。

## 5. 冪等性：同じことが 2 回起きても大丈夫か

**冪等（べきとう）** とは、「同じ処理を何回行っても、1 回行ったときと結果が同じ」という性質です。

![冪等性：二重起動を防ぐ](../images/idempotency.svg)

非同期のシステムでは、**同じメッセージが 2 回届く** ことを前提に作ります。

- S3 → EventBridge のイベントは「**少なくとも 1 回**」届く決まりです（まれに重複する）
- SQS の標準キューも「少なくとも 1 回」届けます
- 失敗したときの Retry で、**同じ処理がもう一度動く** こともあります

この教材では、次のように冪等にしています。

| 場所 | しくみ |
|---|---|
| ワークフローの最初（`ClaimImage`） | `status = WAITING_UPLOAD` のときだけ `PROCESSING` にする **条件付き書き込み**。2 回目は条件に合わず `AlreadyHandled` で終わる |
| サムネイル | 保存する場所を **画像 ID から決める**（`thumbnails/<画像 ID>.jpg`）。2 回作っても上書きされるだけ |
| 補償処理（`DeleteThumbnail`） | ないものを消しても成功する |
| 新着フィード（feed の Lambda） | 項目のキーを **公開日時 + 画像 ID** にする。同じメッセージが 2 回届いても上書きされるだけ |

### 体験：同じイベントでもう一度起動する

04 章や 06 章で公開した画像の ID を 1 つ選び、`replay.py` で、**前回と同じ入力（S3 のイベント）** でワークフローを起動します。

```bash
python replay.py <公開した画像の ID>
```

```text
1 回目の実行: 2b6f...  状態=SUCCEEDED
同じ入力で 2 回目を起動しました: 7c1a...
2 回目の状態=SUCCEEDED  最後に通った状態=AlreadyHandled
画像の状態は変わっていません: status=PUBLISHED
```

2 回目は `ClaimImage` の条件付き書き込みで止まり、Rekognition も通知も **2 回目は動いていません**。

### 体験：API を通さずに置く

```bash
python scenarios.py direct-put
```

自分の AWS の権限で、`uploads/` に直接ファイルを置きます。ワークフローは起動しますが、「アップロード待ち」の項目がないので、`ClaimImage` → `AlreadyHandled` で終わります。**API のチェック（04 章）を通っていないファイルは処理しない** ことが確かめられます。

## 6. SNS → SQS のファンアウトと、DLQ

![SNS → SQS のファンアウトと DLQ](../images/sns-sqs-dlq.svg)

### ファンアウトとフィルターポリシー

ワークフローは、「公開した」「確認待ち」「失敗」を、**1 つの SNS トピック**（`image-pipeline-events`）に流します。SNS は、それを **購読しているすべての相手** に配ります（**ファンアウト**）。ただし、購読ごとの **フィルターポリシー** で、受け取るものを絞っています。

| 購読 | フィルターポリシー | 受け取るもの |
|---|---|---|
| SQS（`image-pipeline-feed`） | `{"type": ["PUBLISHED"]}` | 「公開した」だけ → 新着フィード |
| メール（`adminEmail`） | `{"type": ["REVIEW_REQUESTED", "FAILED"]}` | 「確認待ち」「失敗」だけ → 管理者 |

コンソールの **SNS** → **サブスクリプション** で、それぞれの購読の **サブスクリプションフィルターポリシー** を見てみましょう。

> [!TIP]
> SNS と Lambda の間に **SQS をはさむ** のは、受け取る側（新着フィードの Lambda）が止まっていたり失敗したりしても、メッセージを **キューにためておける** からです。SNS から Lambda を直接呼ぶと、Lambda が失敗し続けたときにメッセージを取りこぼしやすくなります。

### SQS と DLQ のしくみ

1. feed の Lambda は、キューからメッセージを受け取り（最大 5 件ずつ）、新着フィードの項目を書きます。
2. 失敗したメッセージは、**可視性タイムアウト**（60 秒）のあとで、もう一度届きます。
3. **3 回** 受け取っても処理できなかったメッセージは、SQS が **DLQ**（`image-pipeline-feed-dlq`）に移します（`maxReceiveCount: 3`）。

feed の Lambda は、**失敗したメッセージだけ** をキューに戻します（`reportBatchItemFailures`）。5 件のうち 1 件だけ失敗したとき、成功した 4 件まで何回もやり直さずに済みます。

```python
return {"batchItemFailures": failures}   # 失敗したメッセージの ID だけ
```

### 体験：新着フィードを止めて、DLQ に送る

下流のシステム（新着フィード）が止まった、という状況を作ります。

```bash
python feed_switch.py pause
python upload.py samples/pet.png --title "フィードが止まっているときの投稿"
```

画像は **公開** になります（ワークフローは新着フィードを待たない）。しかし、画面の **新着ギャラリーには出てきません**。

キューの様子を見ます。

```bash
python redrive.py status
```

```text
image-pipeline-feed          待機 0 件 / 処理中 1 件
image-pipeline-feed-dlq      待機 0 件 / 処理中 0 件
image-pipeline-events-dlq    待機 0 件 / 処理中 0 件
```

1 回目の失敗のあと、メッセージは可視性タイムアウト（60 秒）の間「処理中」になり、そのあともう一度届きます。**2〜3 分待って** から、もう一度見ます。

```text
image-pipeline-feed          待機 0 件 / 処理中 0 件
image-pipeline-feed-dlq      待機 1 件 / 処理中 0 件
```

3 回失敗して、**DLQ に移りました**。中身を見てみます（消しません）。

```bash
python redrive.py peek
```

CloudWatch Logs の `/aws/lambda/image-pipeline-feed` では、`FAIL ... receiveCount=1`・`2`・`3` のログが見られます。

### 体験：直して、redrive（再処理）する

下流のシステムが直った、とします。

```bash
python feed_switch.py resume
python redrive.py start
```

```text
redrive を開始しました: ...
  状態=COMPLETED  移した数=1 / 1
image-pipeline-feed          待機 0 件 / 処理中 0 件
image-pipeline-feed-dlq      待機 0 件 / 処理中 0 件
```

DLQ のメッセージが元のキューに戻り、今度は成功します。数秒後、画面の **新着ギャラリーに出てきます**。

> [!TIP]
> コンソールでも同じことができます。**SQS** → `image-pipeline-feed-dlq` → **DLQ 再処理の開始**（Start DLQ redrive）を押し、「ソースキューにリドライブ」を選びます。
> DLQ にメッセージがたまったことに気づけるよう、本番では DLQ のメッセージ数に **CloudWatch のアラーム** を付けます（09 章）。

> [!IMPORTANT]
> DLQ は「ゴミ箱」ではなく、**あとで直して再処理するための置き場所** です。原因を直さずに redrive すると、また 3 回失敗して DLQ に戻ってくるだけです。DLQ の保存期間（この教材では 14 日）を過ぎると、メッセージは消えてしまいます。

### EventBridge の DLQ

03 章の ⑩ で、EventBridge のルールのターゲットにも DLQ（`image-pipeline-events-dlq`）を付けました。こちらは、**ワークフローを起動できなかった** イベント（ステートマシンの権限のミス・削除されていた など）が入ります。ふだんは空のはずです。`redrive.py status` で 0 件であることを確かめておきましょう。

## 7. 振り返り：どこで何を守っているか

| 失敗 | 守っているもの | 結果 |
|---|---|---|
| サービスの一時的な混雑 | **Retry**（指数バックオフ + ジッター） | 少し遅れて成功 |
| 壊れた画像・巨大な画像・バグ | **Catch** + **補償処理** | 失敗にして、作りかけを消し、管理者に知らせる |
| 同じイベントが 2 回届く | **条件付き書き込み**・決まった名前で上書き | 1 回だけ処理される |
| 新着フィードが止まっている | **SQS**（ためておく）+ **DLQ** + **redrive** | 直してから、取りこぼさずに再処理 |
| ワークフローを起動できない | EventBridge の **再試行** + **DLQ** | イベントを失わない |

---

## ✅ チェックリスト

- [ ] 一時的なエラーとずっと続くエラーの違いと、Retry・Catch の使い分けを説明できる
- [ ] `flaky` で、Retry の待ち時間が伸びていくことを実行履歴で確かめた
- [ ] `crash` で、補償処理によってサムネイルが消えたことを確かめた
- [ ] 失敗した実行で、エラー名と原因（Cause）を見つけられた
- [ ] `replay.py` と `direct-put` で、二重起動が防がれることを確かめた
- [ ] フィードを止めてメッセージを DLQ に送り、直してから redrive した
- [ ] `feed_switch.py resume` で、フィードを動く状態に戻した

## 💡 考えてみよう

- Retry の対象に `States.ALL`（すべてのエラー）を指定すると、どんな困ったことが起きるでしょうか？
- feed の Lambda で、1 件でも失敗したら **例外を投げて全体を失敗** にする（`batchItemFailures` を使わない）と、どうなるでしょうか？

<details>
<summary>解答例</summary>

- 壊れた画像のような **やり直しても直らないエラー** まで、待ち時間を伸ばしながら何回もやり直すので、失敗が分かるまでに時間がかかり、Lambda や Rekognition の費用もむだになります。プログラムのバグがあると、すべての画像で同じむだが起きます。Retry は「直る見込みのあるエラー」だけに付けるのが基本です。
- 同じバッチの **成功したメッセージまで** キューに戻り、何回も処理し直されます。1 件の「毒入りメッセージ」（何回やっても失敗するもの）があるだけで、同じバッチのほかのメッセージまで 3 回失敗したことになり、**まとめて DLQ に送られて** しまいます。`reportBatchItemFailures` で失敗したものだけを戻すのが安全です（なお、処理自体は冪等にしてあるので、2 回処理されても新着フィードが重複することはありません）。

</details>

[← 06 Rekognition と人の確認](06-rekognition-callback.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)
