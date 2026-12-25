# 06 人の承認を待ち、全部をつなぐ

[← 05 失敗に備える](05-retry-catch.md) ｜ [目次](../README.md) ｜ [次へ：07 答え合わせ（CDK） →](07-cdk.md)

## この章のゴール

- **タスクトークン** を使い、人の返事が来るまでステートマシンを待たせた
- **承認・却下・期限切れ** の 3 つの道を、すべて動かした
- 同じ依頼が 2 回来ても、**二重に処理しない** ことを確かめた
- **スケジュール → イベントバス → ルール → ステートマシン** を、最後までつないだ

---

## 1. タスクトークンのしくみ

![タスクトークンで、人の承認を待つ](../images/task-token.svg)

Task の `Resource` の最後に **`.waitForTaskToken`** を付けると、Step Functions は API を呼んだあと、**だれかが返事をするまで** そこで止まります。返事のときに使う引換券が **タスクトークン** です。

| 返事の API | 意味 | ステートマシンの動き |
|---|---|---|
| **SendTaskSuccess** | 承認 | 次のステートへ進む |
| **SendTaskFailure** | 却下 | エラーになる → Catch で受け止める |
| （返事がない） | 期限切れ | `TimeoutSeconds` を過ぎると `States.Timeout` → Catch |

> [!CAUTION]
> 「メールの中のリンクを押すと承認される」しくみを、**認証なしの公開 URL** で作ってはいけません。URL を知っている人ならだれでも承認でき、メールの安全チェックのソフトがリンクを自動で開いて、**勝手に承認される** こともあります。この教材では、公開の入り口を作らず、**IAM の権限を持つ人** が、手元のツールか CLI から API を呼びます。

## 2. 承認依頼のメールを用意する

1. **Amazon SNS** → **トピック** → **トピックの作成** で、タイプ **スタンダード**、名前 `komorebi-approval` のトピックを作ります。
2. トピックの画面で **サブスクリプションの作成** を押し、プロトコル **Eメール**、エンドポイントに **自分のメールアドレス**（教材では `you@example.com`）を入れて作成します。
3. 届いた確認メールの **Confirm subscription** を押し、状態が **確認済み** になったことを確かめます。

SNS のくわしい使い方は、入門編「[SNS で通知とファンアウト](../../sqs-sns-decoupling/docs/06-sns-fanout.md)」にあります。

## 3. ステートマシンを完成形にする

1. SNS のトピックの画面で、**ARN** をコピーします（`arn:aws:sns:ap-northeast-1:（自分のアカウント ID）:komorebi-approval`）。
2. `komorebi-request-flow` を **編集** し、**コード** を [statemachine/04-approval.asl.json](../statemachine/04-approval.asl.json) に全部置きかえます。
3. コードの中の `arn:aws:sns:ap-northeast-1:123456789012:komorebi-approval` を、**1 でコピーした ARN に書きかえて** 保存します。

> [!WARNING]
> `123456789012` は、例のためのアカウント ID です。書きかえを忘れると、`AskManager` がメールを送れずに失敗し、依頼は `FAILED` になります。

`AskManager` の大事なところです。

```json
"Resource": "arn:aws:states:::sns:publish.waitForTaskToken",
"TimeoutSeconds": "{% $exists($req.approval_timeout_seconds) ? $req.approval_timeout_seconds : 3600 %}",
"Catch": [
  { "ErrorEquals": ["Rejected"], "Next": "MarkRejected" },
  { "ErrorEquals": ["States.Timeout"], "Next": "MarkExpired" },
  { "ErrorEquals": ["States.ALL"], "Next": "MarkFailed" }
]
```

メールの本文には、`$states.context.Task.Token`（タスクトークン）を入れています。期限を決めないと、返事がないまま **最大 1 年** 待ち続けるので、**期限は必ず付けます**。

## 4. 二重の依頼を防ぐ

04 章で使った [events/input-large.json](../events/input-large.json)（KR-1002）を、**そのまま** もう一度実行してみます。

`SaveRequest` のあと、すぐに `AlreadyAccepted` で終わります。記録するときに、次の条件を付けたためです。

```json
"ConditionExpression": "attribute_not_exists(request_id)"
```

「その依頼番号の行が **まだないときだけ** 書く」という意味です。すでにあれば、DynamoDB がエラー（`DynamoDB.ConditionalCheckFailedException`）を返すので、Catch で受け止めて静かに終わります。

EventBridge の配信は **少なくとも 1 回** で、まれに同じイベントが 2 回届きます。何度届いても結果が同じになる性質を **冪等性** と呼びます。

> [!WARNING]
> **学習用の簡略化**：この作りでは、途中で失敗した依頼を **同じ番号で** 送り直しても、`AlreadyAccepted` で終わります。失敗した実行は、リドライブするか、新しい番号で送り直してください。本番では、`status` が `FAILED` なら受け付け直す、のような条件も考えます。

## 5. ルールからステートマシンを起動する

03 章のイベントバスと、ステートマシンをつなぎます。

1. EventBridge で `komorebi-bus` を開き、**ルールを作成** → **Advanced Builder** を選びます。
2. 名前 `komorebi-request-received`、ルールタイプは **イベントパターンを持つルール** にします。
3. パターンに [events/pattern-work-requested.json](../events/pattern-work-requested.json) を貼り付けます。

   ```json
   {
     "source": ["komorebi.reception"],
     "detail-type": ["WorkRequested"]
   }
   ```

4. ターゲットは **AWS のサービス** → **Step Functions ステートマシン** → `komorebi-request-flow` を選びます。
5. 実行ロールは **この特定のリソースについて新しいロールを作成** を選び、名前を `komorebi-rule-role` にします。
6. **追加設定** の **ターゲット入力を設定** で **一致したイベントの一部**（Part of the matched event）を選び、`$.detail` と入れます。
7. **次へ** → **次へ** → **ルールの作成** を押します。

> [!IMPORTANT]
> 手順 6 を忘れると、`id` や `source` を含む **イベント全体** がステートマシンに渡り、`request_id` が見つからずに失敗します。

> [!CAUTION]
> ステートマシンは、最後に `komorebi.flow` というイベントを **同じバス** に発行します。このルールのパターンを `"source": [{ "prefix": "komorebi." }]` のように広くすると、**自分が出したイベントで自分がまた起動する無限ループ** になりかねません。ステートマシンを起動するルールは、`source` と `detail-type` を **はっきり** 書きましょう。

小さい依頼で確かめます。

```bash
python send_requests.py --count 2
python flow_status.py
```

2 件とも、承認なしで **成功** します。`/aws/events/komorebi` のログには、`WorkRequested` に続いて、確定の `RequestConfirmed` も出ています。請求の係などを足したければ、このイベントを受け取るルールを作るだけです。

## 6. 承認・却下・期限切れを試す

### 6-1. 承認する

1. 高額の依頼を 1 件送ります。

   ```bash
   python send_requests.py --count 1 --large
   ```

2. メールが届きます。実行の画面では、`AskManager` が **実行中** のまま止まっています。DynamoDB の `status` は `WAITING_APPROVAL` です。
3. 承認待ちの一覧を見て、承認します（番号は、一覧に出たものに置きかえます）。

   ```bash
   python approve.py list
   python approve.py approve KR-0201101530-01
   ```

4. 実行が続きから動き、`CONFIRMED` になります。

`approve.py` は、**実行履歴** に残っているメッセージからタスクトークンを探しています。うまく見つからないときは、メールの最後の長い文字列を貼り付けて承認できます。

```bash
python approve.py approve --paste
```

> [!WARNING]
> **タスクトークンのメールを、人に転送したり、チャットに貼ったりしないでください**。トークンだけでは承認できず、このアカウントの IAM の権限も必要ですが、本番ではトークンをメールに書かず、データベースに保存して、**ログインが必要な承認画面** から使うのがふつうです。

### 6-2. 却下する

```bash
python send_requests.py --count 1 --large
python approve.py list
python approve.py reject KR-0201101830-01 --reason "訪問日の都合が合わない"
```

Catch の `Rejected` で `MarkRejected` に進み、`status` は `REJECTED`、`reason` に理由が入ります。実行は **成功** です。却下も、業務としては正しい結果だからです。

### 6-3. 返事をしない（期限切れ）

```bash
python send_requests.py --count 1 --large --approval-timeout 60
```

何もせずに 60 秒待つと、`status` が `EXPIRED` になります。期限が切れたあとに承認しようとすると、「もう待っていません」と表示されます。

### 6-4. CLI でも承認できる

ツールを使わずに、API を直接呼ぶこともできます。高額の依頼をもう 1 件送り、メールのトークンを使って実行します（`tools` フォルダで）。

```bash
aws stepfunctions send-task-success --task-output file://../events/approve-output.json --task-token "（メールのタスクトークン）"
```

却下は次のとおりです。`--error` の名前は、Catch の `ErrorEquals` と合わせます。

```bash
aws stepfunctions send-task-failure --error Rejected --cause "schedule" --task-token "（メールのタスクトークン）"
```

> [!NOTE]
> 返事の内容を `file://` で渡しているのは、PowerShell と bash で引用符の扱いが違い、JSON をそのまま書くとエラーになりやすいためです。

## 7. 予定から最後までつなぐ

Scheduler から始まる流れを確かめます。平日 9:00 の予定は無効のまま、**一回限り** の予定で試します。

1. 03 章の 7-1 と同じ手順で、`komorebi-once-flow` という一回限りの予定を **3 分後** に作ります。ロールは `komorebi-scheduler-role`、完了後のアクションは **DELETE** です。
2. 時刻になったら、実行を見ます。

   ```bash
   python flow_status.py
   ```

`KR-REG-…` という番号の実行が **成功** していれば、**スケジュール → バス → ルール → ステートマシン → DynamoDB** がつながりました。[01 章の図](01-overview.md#4-完成する構成) に戻って、1 つ 1 つの部品が何をしているかを、声に出して説明してみましょう。

> [!NOTE]
> 依頼番号に **予定の時刻** を入れているので、Scheduler がやり直しで 2 回発行しても、番号は同じになり、`AlreadyAccepted` で二重処理を防げます。

---

## ✅ チェックリスト

- [ ] 承認・却下・期限切れで、`CONFIRMED`・`REJECTED`・`EXPIRED` になった
- [ ] 同じ依頼番号の 2 回目が、`AlreadyAccepted` で終わった
- [ ] ルールのパターンを広くすると危ない理由を言える
- [ ] 一回限りの予定から、ステートマシンが動いた
- [ ] `komorebi-daily-cleaning` が **無効** のままである

## 💡 考えてみよう

- 承認を待っている間に、責任者が休みでした。期限切れの前に、別の人に知らせるには、どうすればよいでしょうか。
- ルールのターゲットをステートマシンに直接つなぐ代わりに、間に SQS を入れると、何がよくなるでしょうか。

<details>
<summary>解答例</summary>

- `States.Timeout` の Catch の行き先を、「副責任者のトピックに送って、もう一度待つ」ステートにします。期限を短めにして、段階的に知らせる（**エスカレーション**）形です。時間切れになった古いトークンは使えないので、新しいトークンが発行されます。
- 依頼が一度に大量に来たときに **ためておける** ことと、起動できなかった依頼を **DLQ** に残して、あとでやり直せることです。その代わり、キューから取り出してステートマシンを起動するもの（EventBridge Pipes や Lambda）が必要です。

</details>

## 📝 SAA 試験のポイント

- 「ワークフローの途中で **人の承認** を待つ」→ Step Functions **Standard** ＋ **`.waitForTaskToken`**（コールバックパターン）。
- 待っている間、コンピューティングの料金はかからない。**タイムアウト** を必ず付ける。
- EventBridge のルールは、**ステートマシンを直接ターゲットにできる**（IAM ロールが必要）。
- 「少なくとも 1 回」の配信には **冪等性** で備える。DynamoDB の **条件付き書き込み** が定番。
- 自分が発行したイベントで自分を起動する **無限ループ** を避けるため、パターンは具体的に書く。

[← 05 失敗に備える](05-retry-catch.md) ｜ [目次](../README.md) ｜ [次へ：07 答え合わせ（CDK） →](07-cdk.md)
