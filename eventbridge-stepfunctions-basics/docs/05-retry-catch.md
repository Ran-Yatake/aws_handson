# 05 失敗に備える：Retry・Catch・Express

[← 04 Step Functions](04-stepfunctions.md) ｜ [目次](../README.md) ｜ [次へ：06 承認待ちとつなぐ →](06-approval.md)

## この章のゴール

- わざと失敗させて、**途中で止まった実行** と **中途半端に残ったデータ** を見た
- 原因を直してから、**リドライブ** で失敗したところから続けた
- **Retry** と **Catch** を使い分けられる
- **Standard** と **Express** の違いを、実際に動かして確かめた

---

## 1. 失敗には 2 種類ある

![Retry と Catch](../images/retry-catch.svg)

| 種類 | 例 | 対処 |
|---|---|---|
| **一時的な失敗** | 予定表システムが混んでいる・通信が切れた | 少し待って **やり直す**（Retry） |
| **何度やっても同じ失敗** | 行ける班がない・入力が間違っている | やり直さずに、**別の道へ進む**（Catch） |

`komorebi-assign-staff` は、2 種類の例外を投げます。Python の **例外のクラス名** が、そのまま Step Functions の **エラー名** になります。

- `ScheduleSystemBusy`：一時的な失敗
- `NoStaffError`：何度やっても同じ失敗

> [!NOTE]
> **予想を書いてから** 実行してみましょう。「どこで止まるか」「DynamoDB に何が残るか」を先に考えると、結果がよくわかります。

## 2. 実験 A：備えがないと、どうなるか

いまのステートマシン（04 章の最後の形）には、Retry も Catch もありません。

1. `komorebi-request-flow` を、[events/input-down.json](../events/input-down.json)（`"simulate": "down"`、KR-1004）で実行します。
2. 実行は **失敗** になります。グラフで赤くなった `FindStaff` を選び、エラー名 `ScheduleSystemBusy` と原因を確かめます。
3. DynamoDB で `KR-1004` を探します。

`REQUEST` の行は `status` が **`RECEIVED` のまま**、`ROOM#1`・`ROOM#2` の行も残っています。台帳だけを見ると「受け付けて、作業中」に見えますが、実際にはもうだれも処理していません。

> [!IMPORTANT]
> Step Functions は、失敗しても **それまでの書き込みを自動では取り消しません**。失敗したときに「記録を失敗にする」「予約を取り消す」などの後始末を、自分で手順に入れる必要があります。このような取り消しの処理を **補償トランザクション**（Saga パターン）と呼びます。

### 直してから、続きから再開する（リドライブ）

![失敗した実行と、リドライブ](../images/redrive.svg)

1. Lambda の `komorebi-assign-staff` の環境変数 `REPAIRED` を **`true`** に変えて保存します。「予定表システムが直った」という意味です。
2. 失敗した実行の画面を開き、**リドライブ**（Redrive）を押します。
3. `SaveRequest` と `MakeRoomSheets` はやり直されず、**失敗したところから** 続いて、成功します。`KR-1004` の `status` も `CONFIRMED` になります。
4. 次の実験のために、`REPAIRED` を **`false` に戻します**。

> [!NOTE]
> リドライブは **標準ワークフローだけ** の機能で、失敗から **14 日以内** の実行に使えます（執筆時点）。使われるのは **失敗したときと同じ定義** です。ステートマシンの定義のほうを直したときは、リドライブではなく新しく実行します。

## 3. Retry と Catch を足す

ステートマシンを **編集** し、**コード** を [statemachine/03-retry-catch.asl.json](../statemachine/03-retry-catch.asl.json) に全部置きかえて保存します。`FindStaff` に、次の設定が加わりました。

```json
"Retry": [
  {
    "ErrorEquals": ["ScheduleSystemBusy"],
    "IntervalSeconds": 2,
    "BackoffRate": 2,
    "MaxAttempts": 3
  }
],
"Catch": [
  { "ErrorEquals": ["NoStaffError"], "Next": "NoStaff" }
]
```

| 項目 | 意味 |
|---|---|
| `ErrorEquals` | どのエラーのときか |
| `IntervalSeconds` | 最初のやり直しまでの秒数 |
| `BackoffRate` | 待ち時間を何倍ずつのばすか（2 なら 2 秒 → 4 秒 → 8 秒） |
| `MaxAttempts` | **やり直し** の回数の上限（最初の 1 回は数えない） |

ファイルには、Lambda 自体の一時的なエラー（`Lambda.TooManyRequestsException` など）の Retry も入っています。こちらは `"JitterStrategy": "FULL"` で、待ち時間を **ばらばら** にしています。たくさんの実行が、同じ瞬間にいっせいにやり直すのを防ぐためです。

さらに、`ArrangeVisit`（Parallel）全体には `States.ALL`（ほぼすべてのエラー）の Catch を付け、`MarkFailed`（記録を「失敗」にする）→ `RequestFailed`（Fail）へ進むようにしました。

### 実験 B：混雑（やり直せば直る）

[events/input-busy.json](../events/input-busy.json)（KR-1003）で実行します。この入力では、最初の 2 回が失敗し、3 回目で成功します。

```bash
python flow_status.py --detail KR-1003
```

実行の画面では、`FindStaff` を選んで **再試行**（Retry）のタブと、テーブルビューの **タイムライン** を見ます。約 2 秒と約 4 秒の間があいて、実行は **成功** します。

### 実験 C：行ける班がない（別の道へ）

[events/input-nostaff.json](../events/input-nostaff.json)（KR-1005、地区が `island`）で実行します。やり直しは **行われず**、Catch で `NoStaff` → `MarkNoStaff` に進みます。実行は **成功** で、`status` は `NO_STAFF` です。

「班が見つからない」のは、システムの故障ではなく **業務として起こりうる結果** なので、実行を失敗にせず、担当者が手で割り当てられる状態にしています。

### 実験 D：やり直しても直らない

もう一度 [events/input-down.json](../events/input-down.json)（KR-1004）で実行します。2 秒・4 秒・8 秒と待って、3 回やり直してもだめなので、Catch で `MarkFailed` に進みます。実行は **失敗** ですが、実験 A と違って、`KR-1004` の `status` は **`FAILED`** になり、`reason` も残ります。

4 つの実験をくらべましょう。

| 実験 | 実行の結果 | DynamoDB の status |
|---|---|---|
| A：備えなし・停止 | 失敗 | `RECEIVED` のまま |
| B：Retry・混雑 | 成功 | `CONFIRMED` |
| C：Catch・班なし | 成功 | `NO_STAFF` |
| D：Retry → Catch・停止 | 失敗 | `FAILED` |

> [!TIP]
> Retry も **ステートの移動** として数えられ、料金の対象です。`MaxAttempts` を大きくしすぎないようにしましょう。

> [!NOTE]
> 返事が来ないまま待ち続けるのを防ぐには、Task に **`TimeoutSeconds`** を付けます。時間を過ぎると `States.Timeout` というエラーになり、Retry や Catch で受け止められます。06 章で使います。

## 4. Standard と Express

![Standard と Express](../images/standard-vs-express.svg)

ここまで使ってきたのは **標準（Standard）** です。もう 1 つの種類、**Express** を短く体験します。

1. **ステートマシンの作成** → **空白から作成** で、名前 `komorebi-express-test`、タイプ **Express** を選びます。
2. **コード** モードに [statemachine/05-express.asl.json](../statemachine/05-express.asl.json) を貼り付けます。見積もりを計算して 1 秒待つだけのものです。
3. **設定** で、実行ロールに `komorebi-flow-role` を選び、**ログ** のレベルを **OFF** にして作成します。
4. スクリプトで実行します。

```bash
python run_express.py
```

```text
状態: SUCCEEDED
結果: {"request_id": "KR-1002", "total_minutes": 190, "estimate": 28500}
課金の対象: 1100 ミリ秒・64 MB
```

（課金の対象の数は例です）

**同期** で実行したので、結果がその場で返ってきました。Web の API の裏側で使えるのは、この形です。一方、標準のような細かい実行履歴は残りません。Express の履歴を見るには、**CloudWatch Logs への出力** を設定します。

> [!IMPORTANT]
> Express は **`.sync` と `.waitForTaskToken` が使えません**。人の承認を待つ流れには、必ず標準を選びます。また、非同期の Express は **同じ処理が 2 回動くことがある** ので、2 回動いても困らない処理（**冪等** な処理）に使います。

---

## ✅ チェックリスト

- [ ] 実験 A で、`RECEIVED` のまま残ったデータを見た
- [ ] リドライブで、失敗したところから再開した
- [ ] 実験 B〜D の結果が、表と同じになった
- [ ] Lambda の `REPAIRED` を **`false`** に戻した
- [ ] `komorebi-express-test` を同期で実行した

## 💡 考えてみよう

- `NoStaffError` にも Retry を付けると、何が困るでしょうか。
- 実験 D では、`SUPPLIES`（道具の予約）の行が残ることがあります。どう直せばよいでしょうか。

<details>
<summary>解答例</summary>

- 結果は変わらないのに、待ち時間とステートの移動の料金だけが増えます。担当者が気づくのも遅くなります。
- `MarkFailed` の前か後ろに、道具の予約を取り消すステート（DynamoDB の `DeleteItem`）を足します。ロールにも `dynamodb:DeleteItem` の権限が必要です。これが **補償トランザクション** です。

</details>

## 📝 SAA 試験のポイント

- **一時的なエラー** → **Retry**（エクスポネンシャルバックオフ）。**続けられないエラー** → **Catch** で別の道へ。
- Retry が先に働き、使い切ったら Catch。どちらもなければ実行全体が失敗する。
- 分散した処理の取り消し → **Saga パターン（補償トランザクション）** を Step Functions で作る。
- **Standard**：最大 1 年・正確に 1 回・移動の回数で課金。**Express**：最大 5 分・大量で短い処理・回数と時間で課金。
- 長時間・監査・人の承認 → **Standard**。IoT やストリームの大量の短い処理 → **Express**。

[← 04 Step Functions](04-stepfunctions.md) ｜ [目次](../README.md) ｜ [次へ：06 承認待ちとつなぐ →](06-approval.md)
