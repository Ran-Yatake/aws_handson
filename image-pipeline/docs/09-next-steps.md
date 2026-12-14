# 09 発展課題とトラブルシューティング

[← 08 後片付け](08-cleanup.md) ｜ [目次](../README.md)

## この章のゴール

- この教材の構成を、本番に近づけるための次の一歩を知る
- うまく動かないときに、原因を探す手がかりを持つ

---

## 1. 発展課題

> [!WARNING]
> 発展課題を試すと、スタックを作り直したり、費用のかかるリソースを足したりすることがあります。終わったら、必ず [08 後片付け](08-cleanup.md) を実施してください。

### 課題 1：ログインした人だけが投稿できるようにする（難易度 ★★）

この教材の API は認証なしでした。同じシリーズの [認証付きのサーバーレス・チームボード](../../serverless-auth-app/README.md) を参考に、次のように変えてみましょう。

- Cognito のユーザープールを作り、HTTP API の `POST /api/uploads` に **JWT オーソライザー** を付ける
- 投稿者（`owner`）を、画面の入力ではなく **トークンの `sub`** から決める
- 管理者のグループ（例：`moderators`）を作り、承認 / 却下を **画面から** できる API（`POST /api/reviews/{imageId}`）を足す。Lambda で **グループに入っているか** を確かめてから `SendTaskSuccess` を呼ぶ

### 課題 2：画面をプッシュで更新する（難易度 ★★）

画面は 2 秒ごとのポーリングで状態を見ていました。**AWS AppSync Events**（WebSocket）や **API Gateway の WebSocket API** を使い、状態が変わったときにワークフローから画面に **知らせる（プッシュ）** ようにしてみましょう。ワークフローの `Publish` などのあとに、イベントを送る状態を足します。ポーリングと比べて、API の呼び出し回数がどう変わるかも確かめましょう。

### 課題 3：大量の画像をまとめて処理する（難易度 ★★★）

過去に投稿された画像に、あとから **新しいタグ付け** をしたくなったとします。Step Functions の **Distributed Map** を使うと、S3 のオブジェクトの一覧を読み込んで、**数千〜数万の子ワークフローを並列に** 動かせます。同時に動かす数（`MaxConcurrency`）や、失敗をどれだけ許すか（`ToleratedFailurePercentage`）を設定してみましょう。Rekognition の **1 秒あたりの呼び出し回数の上限（クォータ）** にも注意が必要です。

### 課題 4：DLQ にたまったら気づけるようにする（難易度 ★）

07 章では、自分で `redrive.py status` を見て DLQ に気づきました。DLQ の `ApproximateNumberOfMessagesVisible` が 1 以上になったら、**CloudWatch のアラーム** から SNS でメールが届くようにしてみましょう。ステートマシンの `ExecutionsFailed` のメトリクスにもアラームを付けられます。

> [!NOTE]
> CloudWatch のアラームは、**存在しているだけで月額の費用** がかかります（アラームの数ごと）。試し終わったら削除しましょう。

### 課題 5：失敗した実行を「途中から」やり直す（難易度 ★★）

Step Functions の標準ワークフローには、失敗した実行を **失敗した状態から再開** する **redrive** の機能があります（07 章の SQS の redrive とは別のものです）。この教材では、失敗すると補償処理を通って `Fail` で終わるので、redrive しても後始末のあとからの再開になります。「一時的なエラーで失敗したら補償処理をせずに `Fail` で終わり、原因を直してから redrive する」ように、Catch の設計を変えてみましょう。どちらが運用しやすいかを考えてみましょう。

### 課題 6：持ち主のいないサムネイルを掃除する（難易度 ★★）

07 章の WARNING のように、補償処理のあとでサムネイルが書かれてしまうことがまれにあります。**EventBridge Scheduler** で 1 日 1 回 Lambda を動かし、`thumbnails/` のファイルのうち、DynamoDB の項目が `PUBLISHED`・`PENDING_REVIEW`・`REJECTED` でないものを消すようにしてみましょう。

### 課題 7：画像の向き・個人情報の自動処理（難易度 ★★★）

- Rekognition の **DetectFaces** で顔を見つけ、Pillow で **ぼかし** を入れたサムネイルを作ってみましょう（Parallel の枝を足す、または順番に並べる）。
- **DetectText** で、写っている文字（電話番号のようなパターン）を見つけたときだけ確認待ちにする、のように判定を細かくしてみましょう。

### 課題 8：Express ワークフローと組み合わせる（難易度 ★★）

人の確認を待たない部分（サムネイルと判定）だけを **Express ワークフロー** にして、標準ワークフローから **子ワークフロー** として呼ぶ（`StartExecution.sync`）構成にしてみましょう。たくさん投稿されたときの費用が、標準だけのときとどう変わるかを、料金ページで比べてみましょう。

## 2. トラブルシューティング

### 準備・デプロイのとき

| 症状 | 原因 | 対処 |
|---|---|---|
| `cdk synth` で `Pillow のレイヤーが見つかりません` | `layers/pillow/python/PIL` がない | 02 章の 6 節。`tools` で `python build_layer.py` |
| `build_layer.py` で `No matching distribution found for pillow` | pip が古い・Python 3.12 用の wheel が見つからない | `python -m pip install --upgrade pip` してからもう一度。インターネットへの接続も確認 |
| `... is not bootstrapped` | ブートストラップしていない | 02 章の 9 節。`npx cdk bootstrap` |
| `Resource of type ... with identifier image-pipeline-... already exists` | 同じアカウント・リージョンに、すでに 1 セットある（前回の削除が終わっていない など） | 前回のスタックを削除してから、もう一度デプロイ |
| 確認待ち・失敗のメールが届かない | 購読を **確認** していない・迷惑メール・`adminEmail` が空 | 03 章の 5 節。SNS のサブスクリプションが **確認済み** か確認 |

### アップロードのとき（04 章）

| 症状 | 原因 | 対処 |
|---|---|---|
| 画面に「API の URL を設定してください」 | `web/config.json` がない | `python stack_outputs.py --web`、または URL を貼り付けて保存 |
| 画面で `Failed to fetch`、コンソールに CORS のエラー | `file://` で開いている・API の URL が違う | `python -m http.server 8000` で開く。URL の末尾に余分なパスがないか確認 |
| S3 が **403** `AccessDenied`（`Invalid according to Policy`） | フォームの値が policy の条件と合わない（Content-Type の書き換えなど） | 受け取った `fields` を **そのまま全部** 送っているか確認。`file` は最後 |
| S3 が **403** `AccessDenied`（`Policy expired`） | 署名付き URL の有効期限（300 秒）が切れた | もう一度 `POST /api/uploads` からやり直す |
| S3 が **400** `EntityTooLarge` | 5 MB を超えている | 小さい画像にする（`cdk.json` の `maxUploadMB` は Rekognition の上限の 5 MB 以下に） |
| API が **429** | API Gateway のスロットリング | 少し待つ。スクリプトをループで回していないか確認 |

### ワークフローのとき（05〜07 章）

| 症状 | 原因 | 対処 |
|---|---|---|
| アップロードしたのに **アップロード待ち** のまま | ワークフローが起動していない | EventBridge のルールの **モニタリング**（`TriggeredRules`・`FailedInvocations`）を確認。`redrive.py status` で `image-pipeline-events-dlq` にイベントがないか確認 |
| 実行が `AlreadyHandled` で終わる | 「アップロード待ち」の項目がない（API を通っていない・すでに処理した） | 正常な動き（07 章）。API から投稿し直す |
| `MakeThumbnail` が `Runtime.ImportModuleError` / `cannot import name '_imaging'` | Pillow のレイヤーのアーキテクチャや Python のバージョンが合っていない | `build_layer.py` が `manylinux_2_28_aarch64`・`3.12` で作ったか確認。作り直して `cdk deploy` |
| `MakeThumbnail` が `Sandbox.Timedout` / `States.Timeout` | 画像が大きく、30 秒で終わらない | `maxPixels` を小さくするか、Lambda のメモリを増やす |
| `DetectModerationLabels` が `AccessDenied` / `Rekognition.InvalidS3ObjectException` | ステートマシンのロールが S3 を読めない・キーが違う | ステートマシンのロールに `uploads/*` の `s3:GetObject` があるか確認 |
| エラー名が `Rekognition.InvalidImageFormatException` | 壊れた画像・JPEG / PNG 以外 | 正常な動き（07 章の `broken`） |
| `sign_text.png` が確認待ちにならない | Rekognition が `Text` のラベルを返さなかった | 06 章の NOTE。表示されたラベルを `rules.py set --review-labels` で指定 |
| `review.py approve` で `TaskTimedOut` | 確認待ちのタイムアウトを過ぎた・実行が止められた | 正常な動き。もう一度投稿して試す |
| `review.py` で「確認待ちではありません」 | トークンを保存する前・すでに承認 / 却下した | 数秒待ってから `review.py list` |
| JSONata のエラー（`States.QueryEvaluationError`） | 式の中で、ない値を参照した・型が違う | 実行履歴で、その状態の **入力** と **変数** を確認。Workflow Studio の **テスト状態**（TestState）で式を試せる |

### 通知・キューのとき（07 章）

| 症状 | 原因 | 対処 |
|---|---|---|
| 公開されたのに新着ギャラリーに出ない | feed の Lambda が失敗している・フィードを止めたまま | `feed_switch.py status`。CloudWatch Logs の `/aws/lambda/image-pipeline-feed` を確認。DLQ にあれば直してから `redrive.py start` |
| DLQ にすぐ移らない | 可視性タイムアウト（60 秒）× 3 回分の時間がかかる | 2〜3 分待つ。数は「おおよそ」なので少し遅れて変わる |
| `redrive.py start` が `FAILED` | 元のキューが削除されている・権限がない | エラーの `FailureReason` を確認 |

> [!TIP]
> 困ったときは、**画像の状態（DynamoDB）→ Step Functions の実行履歴 → Lambda のログ** の順に見ると、どこで止まったかが分かります。状態が `WAITING_UPLOAD` のままなら「起動の前」、`PROCESSING` のままなら「ワークフローの途中」、`FAILED` なら「エラー名と原因」を見ましょう。

---

## ✅ チェックリスト

- [ ] 興味のある発展課題を 1 つ選び、何を変えればよいかを説明できる
- [ ] 「アップロード待ちのまま」「処理中のまま」「失敗」のそれぞれで、どこを確かめればよいかを説明できる
- [ ] 08 章の後片付けを実施した

## 💡 考えてみよう

- この教材の「学習用の簡略化」（認証なしの API・CORS の `*`・Scan で探す確認待ちの一覧など）のうち、本番にするとき **最初に** 直すべきものはどれだと思いますか？ 理由も考えてみましょう。
- 画像の処理を、Step Functions を使わずに **S3 のイベント通知 → Lambda 1 つ** で全部書くこともできます。どんな規模・どんな要件なら、そのほうがよいでしょうか？

<details>
<summary>解答例</summary>

- 正解は 1 つではありませんが、**認証なしの API** が最優先です。だれでも投稿できると、不適切な画像を大量に送られて管理者の確認の仕事が増えたり、Rekognition などの費用がふくらんだりします。ログインした人だけが投稿でき、投稿者が分かるようにすれば、利用の制限や、問題のある利用者への対応もできます。次に、CORS を自分のサイトのドメインだけにし、確認待ちの一覧を GSI で引けるようにします。
- 「サムネイルを作るだけ」のように、**手順が 1 つで、分かれ道も待ち合わせもない** 処理なら、Lambda 1 つのほうが簡単で、費用も小さくなります。一方、並列の処理・人の確認・失敗したときの後始末・実行ごとの履歴の確認が必要になると、Lambda の中にそれを全部書くのは大変で、15 分の実行時間の上限もあります。**手順と失敗の扱いが複雑になってきたら Step Functions** と考えるとよいでしょう。

</details>

[← 08 後片付け](08-cleanup.md) ｜ [目次](../README.md)
