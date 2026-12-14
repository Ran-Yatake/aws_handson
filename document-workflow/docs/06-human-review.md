# 06 人の確認を組み込もう（コールバックと確認画面）

[← 05 ルールで検証](05-validate-rules.md) ｜ [目次](../README.md) ｜ [次へ：07 通知・監査・比較 →](07-notify-audit-compare.md)

## この章のゴール

- **タスクトークン**（`.waitForTaskToken`）で、ワークフローが人の判断を待つしくみを説明できる
- 確認の API が、**二重に押されても 1 回だけ** ワークフローを再開するしくみを説明できる
- 確認者の画面で、元の書類と読み取り結果を見比べ、**値を直して** 承認 / 差し戻しできる
- 確認の **時間切れ** を体験し、安全側（差し戻し）に倒す設計を説明できる

---

## 1. コールバック：止めて、待って、続ける

![人の確認を待つしくみ](../images/callback-review.svg)

Step Functions の **`.waitForTaskToken`**（コールバック）を使うと、ワークフローは「**タスクトークン**（その待ちに付けられた、1 回だけ使える合言葉）」をどこかに渡して **止まり**、だれかがそのトークンで `SendTaskSuccess`（または `SendTaskFailure`）を呼ぶまで待ちます。

| 番号 | だれが | 何をするか |
|---|---|---|
| 1 | ワークフロー（`WaitForReview`） | DynamoDB の申請（META）に、タスクトークンを書いて **止まる** |
| 2・3 | 確認者の画面 → API | 確認待ちの申請を読む（**トークンは画面に返さない**） |
| 4・5 | 確認者の画面 → API | 承認 / 差し戻しを送る。API は **条件付き更新** で「判断中（`DECIDING`）」にし、トークンを消す |
| 6 | API | `SendTaskSuccess(トークン, 判断の内容)` を呼ぶ → ワークフローが **続きから動く** |

> [!NOTE]
> 標準ワークフローは **状態遷移の数** で課金されるので、**待っている間の費用はかかりません**。待てる時間は最大 1 年です（この教材では `reviewTimeoutMinutes` で区切ります）。コールバックの基本（トークンの受け渡し・時間切れ）は、姉妹教材の [画像投稿アプリの非同期処理パイプライン](../../image-pipeline/docs/06-rekognition-callback.md) でも扱っています。この教材では、**だれが・どの値を直して・なぜ判断したか** を残すことに重点を置きます。

## 2. コードを読む（⑧ WaitForReview）

`infra/lib/workflow.ts` の ⑧ を開きます。

```ts
const waitForReview = tasks.CallAwsService.jsonata(this, 'WaitForReview', {
  service: 'dynamodb',
  action: 'updateItem',
  integrationPattern: sfn.IntegrationPattern.WAIT_FOR_TASK_TOKEN,   // ★ トークンを渡して待つ
  parameters: {
    TableName: table.tableName,
    Key: { pk: { S: '{% "CLAIM#" & $claimId %}' }, sk: { S: 'META' } },
    UpdateExpression: 'SET reviewToken = :token, reviewRequestedAt = :now',
    ConditionExpression: '#status = :pending',
    ...
      ':token': { S: '{% $states.context.Task.Token %}' },
  },
  taskTimeout: sfn.Timeout.duration(Duration.minutes(props.reviewTimeoutMinutes)),
  assign: {
    reviewDecision: '{% $states.result.decision %}',
    reviewer: "{% $exists($states.result.reviewer) ? $states.result.reviewer : 'reviewer' %}",
    reviewComment: "{% $exists($states.result.comment) ? $states.result.comment : '' %}",
  },
});
waitForReview.addCatch(reviewTimedOut, { errors: ['States.Timeout'] });
```

- **Lambda を使わずに**、DynamoDB の `UpdateItem` を直接呼んで（SDK 統合）、トークン（`$states.context.Task.Token`）を保存します。
- `integrationPattern: WAIT_FOR_TASK_TOKEN` にすると、`UpdateItem` が終わっても次へ進まず、**トークンが返ってくるまで待ちます**。
- `SendTaskSuccess` の `output`（`{"decision": "approve", "reviewer": "…", "comment": "…"}`）が、この状態の **結果**（`$states.result`）になります。それを変数に入れて、次の `ReviewDecision`（Choice）で分けます。
- `taskTimeout` を過ぎると `States.Timeout` のエラーになり、`ReviewTimedOut` → **差し戻し** に進みます。確認されないまま放っておかれた申請を、**自動で承認してしまわない**（安全側に倒す）ためです。

## 3. コードを読む（API の decision）

`lambda/api/app.py` の `decide_claim()` を開きます。

1. 申請が `PENDING_REVIEW` で、トークンがあることを確かめる（なければ `409`）
2. 確認者が直した値で、**ルールをもう一度チェック** する
   - **規程に合わない点が残ったまま承認** するときは、**コメント（理由）が必須**
   - **差し戻し** のときも、コメント（理由）が必須（申請者へのメールに入る）
3. **条件付き更新**：`status = PENDING_REVIEW かつ reviewToken = 読んだトークン` のときだけ、`DECIDING` にして **トークンを消す**
4. 直した項目があれば監査ログ `FIELDS_CORRECTED`（直す前と後）、判断を `REVIEW_DECIDED` に書く
5. `SendTaskSuccess` を呼ぶ

3 の条件付き更新のおかげで、確認者が **ボタンを 2 回押しても**、2 人の確認者が **同時に押しても**、成功するのは 1 回だけです（2 回目は `409`）。トークンを先に消すので、同じトークンで 2 回 `SendTaskSuccess` を呼ぶこともありません。

> [!IMPORTANT]
> **タスクトークンは、画面にも申請者の API にも返しません**。トークンを持っている人は、だれでもワークフローを再開できてしまうからです。トークンは DynamoDB の中だけに置き、合言葉を確かめた API の Lambda だけが使います（`claim_view()` でトークンを取り除いています）。

> [!WARNING]
> **確認者の確認は「合言葉」だけの、学習用の簡略化です**。合言葉を知っている人はだれでも承認でき、「だれが承認したか」も画面で入力した名前を信じるしかありません。本番では、[認証付きのサーバーレス・チームボード](../../serverless-auth-app/README.md) のように **Cognito でログイン** し、**経理部のグループ** の人だけが確認の API を呼べるようにして、承認者の名前は **ログインの情報（JWT）から** 記録します（09 章の課題 1）。また、**申請した本人が自分の申請を承認できない** ようにする（職務の分離）のも大事です。

## 4. 確認者の画面を開く

`http://localhost:8000/review.html` を開きます（03 章の Web サーバーが動いていること）。

1. **合言葉（reviewerKey）** に、`cdk.json` に書いた合言葉を入れます。
2. **確認者の名前** はそのまま（経理部 豆田）でかまいません。
3. **保存して読み込む** を押すと、左に **確認待ち** の一覧が出ます。

> [!NOTE]
> 合言葉は、ブラウザの **sessionStorage**（タブを閉じると消える場所）に入れています。画面のソース（`web/js/review.js`）でも確かめてみましょう。

![確認者の画面](../images/review-screen.svg)

一覧から申請を選ぶと、次のものが表示されます。

| 場所 | 中身 |
|---|---|
| 左 | 元の書類（**数分だけ使える署名付き URL** で表示）。画像の書類には、OCR の行の枠を **信頼度の色**（緑 90 以上・黄 70〜89・赤 70 未満）で重ねて描きます。枠にマウスを乗せると、読んだ文字と信頼度が出ます |
| 右上 | **確認が必要な理由**（05 章のルールの結果） |
| 右中 | 読み取り結果（直せる）と、項目ごとの **信頼度のバッジ**・根拠（`ocr-line` など）・参考として方式 A の値 |
| 右下 | 明細・コメント・**もう一度チェック**・**承認する**・**差し戻す**、監査ログ |

> [!TIP]
> PDF の書類（08・09）は、ブラウザの PDF ビューアーで表示し、枠は描きません。OCR の位置は画像の大きさに対する割合なので、PDF でも描けますが、ページの表示の大きさを合わせる処理が必要になるためです（09 章の課題）。

## 5. やってみる：確認待ちを判断する

05 章の `scenarios.py` で確認待ちになった申請を、次の表を参考に判断しましょう。**正解は 1 つではありません**。M-01 を読み、理由をコメントに書くことが大事です。

| 書類 | 確認が必要な理由 | 判断の例 |
|---|---|---|
| `00_practice_taxi.jpg` | 信頼度が低い | 書類と見比べ、合っていれば **承認**。読み違いがあれば値を直してから承認 |
| `03_receipt_taxi_hand.jpg` | タクシーの理由がない | **差し戻し**（「タクシーの利用理由を目的に書いて、もう一度申請してください」） |
| `04_receipt_dinner.png` | 交際費の上限超え（1 人 6,100 円） | **差し戻し**、または部長の主催なら（1 人 8,000 円まで）理由を書いて **承認** |
| `05_receipt_total_mismatch.png` | 明細の合計と合計の印字が合わない | 明細を足し算して確かめ、**差し戻し**（店に正しい領収書の再発行を頼む） |
| `06_receipt_late.png` | 申請の期限切れ | 遅延理由書と部門長の承認を確認できたとして、理由を書いて **承認** |
| `08_invoice_monitor.pdf` | 5 万円以上の物品 | **差し戻し**（「備品申請（M-04）で手配してください」） |
| `11_receipt_ok_rescan.jpg` | 二重申請の疑い | 01 と見比べ、同じ領収書なら **差し戻し** |

### 値を直してからチェックする

`05_receipt_total_mismatch.png` を開き、**合計** の値を明細の合計（3960）に直して **直した値でもう一度チェック** を押してみましょう。`TOTAL_MISMATCH` が消えることを確かめます（このチェックは保存しません）。

ただし、**書類に印字された合計は 3,690 円** です。値を直して承認すると、「書類と違う金額で精算する」ことになります。**人の確認で直してよいのは「読み間違い」であって、「書類の誤り」ではありません**。ここでは差し戻すのが適切でしょう。

### 承認 / 差し戻しをする

コメントを書いて **承認する**（または **差し戻す**）を押します。数秒後に一覧が更新され、状態が **承認** / **差し戻し** になります。申請者（自分）にメールが届きます。

> [!TIP]
> スクリプトでも同じことができます（合言葉は `cdk.json` か環境変数 `REVIEWER_KEY` から読みます）。
>
> ```bash
> python review.py list
> python review.py show <申請 ID>
> python review.py approve <申請 ID> --comment "遅延理由書と部門長の承認を確認済み"
> python review.py return <申請 ID> --comment "備品申請（M-04）で手配してください"
> python review.py approve <申請 ID> --set total=2680 --comment "手書きの金額を書類で確認"
> ```

### 2 回押してみる

判断が済んだ申請で、もう一度 `python review.py approve <申請 ID> --comment "2 回目"` を実行してみましょう。`409`（`this claim is not waiting for review`）になり、ワークフローは動きません。

## 6. 時間切れを体験する

確認の時間切れを、短い時間で試します。`infra` フォルダで、**待ち時間を 3 分にして** デプロイし直します（ステートマシンの定義だけが変わります）。

```bash
cd infra
npx cdk deploy -c reviewTimeoutMinutes=3
```

`tools` フォルダで、05 章で **差し戻した** `03_receipt_taxi_hand.jpg` をもう一度申請します（差し戻された申請の二重提出のキーは解放されるので、出し直せます）。

```bash
python submit.py samples/03_receipt_taxi_hand.jpg --category transport --purpose "お客さま先への移動" --no-wait
```

確認待ちになったら、**何もせずに 3 分以上待ち** ます。その後、`python review.py show <申請 ID>` で状態が **差し戻し（RETURNED）** になり、理由が「確認の期限（3 分）を過ぎました」になっていることを確かめます。Step Functions のコンソールでは、`WaitForReview` が **`TaskTimedOut`** になり、`ReviewTimedOut` に進んだことが分かります。

終わったら、待ち時間を元に戻します。

```bash
npx cdk deploy
```

> [!NOTE]
> `-c` で渡した値は、そのコマンドのときだけ使われます。`-c` を付けずにデプロイすると、`cdk.json` の値（120 分）に戻ります。待っている途中の実行は、**デプロイした時点の定義のまま** 動き続けます。

---

## ✅ チェックリスト

- [ ] タスクトークンを DynamoDB に置き、API で `SendTaskSuccess` を呼ぶ流れを説明できる
- [ ] トークンを画面に返さない理由と、二重に押しても 1 回だけ再開するしくみを説明できる
- [ ] 確認者の画面で、信頼度の色・理由・監査ログを見た
- [ ] 値を直して「もう一度チェック」し、承認 / 差し戻しをした
- [ ] 時間切れで自動的に差し戻されることを確かめ、待ち時間を元に戻した

## 💡 考えてみよう

- 時間切れのときに、「差し戻し」ではなく「自動で承認」にすると、どんな問題が起きるでしょうか？ 逆に、差し戻しにすることの欠点は何でしょうか？
- 確認者が値を直したとき、信頼度を 100（根拠 `human`）にしています。これは正しい扱いでしょうか？

<details>
<summary>解答例</summary>

- 自動で承認にすると、「確認者が休みだった」「メールに気づかなかった」だけで、読み間違いや規程違反の申請が承認されてしまいます。経理のような **間違えると取り返しにくい** 業務では、判断できないときは安全側（承認しない）に倒すのが基本です。欠点は、申請者がもう一度申請する手間がかかり、精算が遅れることです。実際には、期限の少し前に確認者に **催促のメール** を送る、確認者を **複数人** にする、などで時間切れ自体を減らします（09 章の課題）。
- 「人が書類を見て確かめた値」という意味では、機械の読み取りより確かなので 100 にしています。ただし、人も間違えます。監査ログに **直す前と後の値・直した人** を残しているので、後から「だれが・何を直したか」を確かめられることが大事です。値を大きく直した申請は、別の人がもう一度確認する（ダブルチェック）というルールを作ることもできます。

</details>

[← 05 ルールで検証](05-validate-rules.md) ｜ [目次](../README.md) ｜ [次へ：07 通知・監査・比較 →](07-notify-audit-compare.md)
