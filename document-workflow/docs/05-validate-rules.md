# 05 規程のルールで検証しよう

[← 04 読み取りと信頼度](04-read-documents.md) ｜ [目次](../README.md) ｜ [次へ：06 人の確認 →](06-human-review.md)

## この章のゴール

- 経費精算手順書（M-01）の規程を、**プログラムのルール** にする方法を説明できる
- ルールを **AWS を使わずに手元で試す** ことができる
- **二重提出** を、DynamoDB の **条件付き書き込み** で見つけるしくみを説明できる
- 11 種類のサンプルをまとめて申請し、**期待どおりの行き先** になるかを確かめる

---

## 1. Validate の Lambda がしていること

`lambda/validate/app.py` は、ワークフローの ⑦ の後半で呼ばれ、次の順に処理します。

1. 2 つの方式の結果（S3 の `textract.json`・`bedrock.json`）を読む
2. **使う値を選ぶ**：方式 B（Bedrock）の値を使う。B が失敗していたら方式 A（Textract + ルール）の値を使い、`LLM_UNAVAILABLE`（人が確認する）を付ける。**両方とも失敗していたら、エラー（`ExtractionFailed`）にする**（申請は `FAILED`）
3. 値を **正規化** する（全角 → 半角、「¥1,980」→ `1980`、「令和8年12月7日」→ `2026-12-07` など）
4. 項目ごとの **信頼度** を決める（04 章）
5. **規程のルール** と **二重提出** をチェックし、理由（issue）の一覧を作る
6. 理由の重大度から **行き先**（`decision`）を決める
7. DynamoDB に、申請（META）・明細（`LINE#`）・監査ログ（`EXTRACTED`・`VALIDATED`）を書く

申請の **状態**（`status`）は、Validate では変えません。状態を変えるのはワークフローの役目です（行き先によって、承認・確認待ち・差し戻しのどれにするかが違うため）。

## 2. 規程をルールにする

ルールは `lambda/common/python/expense_rules.py` にまとめています。AWS を使わない **純粋な関数** だけなので、手元で試すことも、Lambda で使うこともできます（レイヤーで配っています）。

規程の数字は、ファイルの最初の `POLICY` に集めています。

```python
POLICY = {
    "deadline_business_day": 5,          # 3. 使った月の翌月の第 5 営業日まで
    "max_age_months": 3,                 # 3. 使った日から 3 か月を過ぎた費用は原則精算できない
    "pre_approval_amount": 10_000,       # 4.2 物品 1 件 1 万円以上は購入前に部門長の承認
    "equipment_amount": 50_000,          # 4.2 1 件 5 万円以上の備品は経費精算ではなく備品申請（M-04）
    "entertainment_per_person": 5_000,   # 4.3 交際費は参加者 1 人あたり 5,000 円（税込）まで
    "entertainment_per_person_manager": 8_000,  # 4.3 部長以上が主催する場合は 8,000 円まで
    "receipt_required_amount": 30_000,   # 4.4 1 件 3 万円以上は領収書が必須
    "min_confidence": 85,                # 読み取りの信頼度がこれ未満の重要な項目は、人が確認する
}
```

コメントの番号は、[経費精算手順書（M-01）](../../manual-qa-assistant/manuals/01-expense-reimbursement.md) の節の番号です。**規程が変わったら、どこを直せばよいかがすぐ分かる** ようにしています。

![規程のルールと行き先の決め方](../images/rules-decision.svg)

| コード | 重大度 | 何を調べるか | 規程 |
|---|---|---|---|
| `MISSING_FIELD` | REVIEW | 発行者・日付・合計が読めたか | ― |
| `LOW_CONFIDENCE` | REVIEW | 発行者・日付・合計の信頼度が 85 以上か | ― |
| `DATE_IN_FUTURE` | REVIEW | 日付が申請日より後になっていないか | ― |
| `EXPIRED` | **RETURN** | 使った日から 3 か月を過ぎていないか | 3. |
| `LATE` | REVIEW | 翌月の第 5 営業日を過ぎていないか（遅延理由書が必要） | 3. |
| `TOTAL_MISMATCH` | REVIEW | 明細の合計（または 明細の合計 + 消費税）が、合計金額と同じか | ― |
| `ITEM_MISMATCH` | REVIEW | 明細の 数量 × 単価 = 金額 か | ― |
| `NEED_PRE_APPROVAL` | REVIEW | 物品 1 万円以上・交際費で、事前承認があるか | 4.2・4.3 |
| `EQUIPMENT` | REVIEW | 物品 5 万円以上（備品申請の対象）ではないか | 4.2 |
| `NO_ATTENDEES` / `OVER_LIMIT` | REVIEW | 交際費の人数があるか・1 人あたりの上限を超えていないか | 4.3 |
| `RECEIPT_REQUIRED` | REVIEW | 3 万円以上で、書類が領収書・請求書か | 4.4 |
| `TAXI_REASON` | REVIEW | タクシーなら、目的の欄に理由（22 時以降・荷物・体調など）があるか | 4.1 |
| `DUPLICATE_FILE` | **RETURN** | 同じファイルがすでに出されていないか | 5. |
| `DUPLICATE_SUSPECT` | REVIEW | 発行者・日付・合計が同じ申請がないか | 5. |
| `REG_NUMBER_*` | INFO | 適格請求書の登録番号（T + 13 桁）があるか（表示だけ） | ― |

行き先は、**いちばん重い重大度** で決まります（`decide()`）。

| 理由の中に | 行き先 |
|---|---|
| RETURN が 1 つでもある | `AUTO_RETURN`（自動で差し戻し） |
| REVIEW が 1 つでもある | `REVIEW`（人が確認） |
| INFO だけ・何もない | `AUTO_APPROVE`（自動で承認） |

> [!NOTE]
> **ルールの限界**：タクシーの理由は「目的の欄に、決めた言葉があるか」だけで判定する簡易版です。祝日は 2026〜2027 年の国民の祝日だけを持っています（本番では会社の休日カレンダーを使います）。「社内の人だけの飲食ではないか」（4.3）や「出張ではないか」（2.）のように、書類から判断できない規程は、ルールにしていません。**ルールにできない判断こそ、人の確認の出番** です。

> [!TIP]
> 期限（`LATE`・`EXPIRED`）は、**申請を作った日**（META の `createdAt`）を基準に判定します。ワークフローが遅れて動いても、申請者に不利にならないようにするためです。

## 3. 手元でルールを試す

`tools` フォルダ（venv を有効化）で、次のコマンドを実行します。**AWS は使いません**（費用もかかりません）。

```bash
python try_rules.py
```

```text
申請日: 2026-12-08

OK  問題なし                             → AUTO_APPROVE（期待: AUTO_APPROVE）
OK  合計が読めない                          → REVIEW      （期待: REVIEW）
      [REVIEW] MISSING_FIELD        合計金額が読み取れませんでした
...
OK  期限を過ぎた（10 月 15 日に使った）            → REVIEW      （期待: REVIEW）
      [REVIEW] LATE                 申請の期限（2026-11-09・翌月の第 5 営業日）を過ぎています。遅延理由書と部門長の承認が必要です
OK  3 か月を過ぎた（8 月 1 日に使った）            → AUTO_RETURN （期待: AUTO_RETURN）
      [RETURN] EXPIRED              使った日（2026-08-01）から 3 か月を過ぎています（原則として精算できません）
...
14 / 14 件が期待どおりでした。
```

申請の期限だけを調べることもできます。

```bash
python try_rules.py --deadline 2026-11-20
```

```text
2026-11-20 に使った費用 → 申請期限は 2026-12-07（翌月の第 5 営業日）
                       → 2027-02-20 を過ぎると原則精算できません
```

> [!TIP]
> ルールを書き換えたら、**まず `try_rules.py` で試してから** `npx cdk deploy` します。デプロイしなくても、ルールの間違いに早く気づけます。Lambda と同じファイルを読み込んでいるので、手元で通ったルールがそのまま Lambda で動きます。

## 4. 二重提出を見つける

規程の 5. には「同じ費用を二重に申請しないでください」とあります。この教材では、2 種類のキーで二重提出を見つけます。

| キー（DynamoDB の pk） | 作り方 | 同じものがあったら |
|---|---|---|
| `FILEHASH#<sha256>` | ファイルの中身の **ハッシュ（SHA-256）** | **同じファイル** → `DUPLICATE_FILE`（自動で差し戻し） |
| `DOCKEY#<ハッシュ>` | 「発行者 \| 日付 \| 合計」のハッシュ | **撮り直した同じ領収書かも** → `DUPLICATE_SUSPECT`（人が確認） |

どちらも、**条件付き書き込み** で調べます（`lambda/validate/app.py` の `claim_key()`）。

```python
table.put_item(
    Item={"pk": pk, "sk": "KEY", "claimId": claim_id, "at": now_iso()},
    ConditionExpression="attribute_not_exists(pk) OR claimId = :me",
    ExpressionAttributeValues={":me": claim_id},
)
```

- そのキーがまだなければ、**自分の申請 ID を登録して成功** します（二重提出ではない）。
- すでにほかの申請 ID で登録されていれば、`ConditionalCheckFailedException` になります（二重提出の疑い）。
- 「調べてから書く」の 2 回に分けると、ほぼ同時に 2 件が来たときに両方とも「なかった」と判断してしまいます。**1 回の条件付き書き込みにすると、必ずどちらか 1 件だけが成功** します。

> [!NOTE]
> 前の申請が **差し戻し（`RETURNED`）や失敗（`FAILED`）で終わっていた** ときは、キーを自分の申請に付け替えて、二重提出とはしません。差し戻された申請を、直して出し直せるようにするためです。

## 5. まとめて申請する（シナリオ）

`tools/scenarios.py` は、`make_samples.py` が作った 11 個の書類を、決められた申請の内容（費用の種類・目的・人数・事前承認）で申請し、**期待どおりの行き先になったか** を表にします。最後に、**01 と同じファイルをもう一度申請** して、二重提出も試します。

```bash
python scenarios.py --list   # 一覧だけ
python scenarios.py          # 全部申請する（数分かかります）
```

```text
====================================================================================================
ファイル                               期待           結果           理由（INFO を除く）
----------------------------------------------------------------------------------------------------
01_receipt_ok.png                  AUTO_APPROVE AUTO_APPROVE OK
02_receipt_books_tilt.png          AUTO_APPROVE AUTO_APPROVE OK
03_receipt_taxi_hand.jpg           REVIEW       REVIEW       OK TAXI_REASON, LOW_CONFIDENCE
04_receipt_dinner.png              REVIEW       REVIEW       OK OVER_LIMIT
05_receipt_total_mismatch.png      REVIEW       REVIEW       OK TOTAL_MISMATCH
06_receipt_late.png                REVIEW       REVIEW       OK LATE
07_receipt_expired.png             AUTO_RETURN  AUTO_RETURN  OK EXPIRED
...
11_receipt_ok_rescan.jpg           REVIEW       REVIEW       OK DUPLICATE_SUSPECT
01_receipt_ok.png（2 回目）          AUTO_RETURN  AUTO_RETURN  OK DUPLICATE_FILE
----------------------------------------------------------------------------------------------------
12 / 12 件が期待どおり。★ は期待と違うもの（読み取りの結果しだいで変わることがあります。05 章）
```

結果の欄は、自動で決まったものは行き先（`AUTO_APPROVE`・`AUTO_RETURN`）、人の確認を待っているものは `REVIEW` です。確認待ちの申請は、06 章で確認者として判断します。

> [!IMPORTANT]
> **読み取りの結果は、毎回少しずつ変わります**（特に生成 AI）。手書き・かすれの書類で信頼度が 85 を下回ったり、明細の読み方が変わって `TOTAL_MISMATCH` が付いたりして、**期待と違う行き先になることがあります**。違ったものは、`python show.py <申請 ID>` で理由を調べてみましょう。「なぜそうなったか」を説明できれば、この章の目標は達成です。

> [!WARNING]
> `scenarios.py` は、1 回で 12 件申請します（Textract 12 ページ・Bedrock 12 回など）。**何度も繰り返し実行しないでください**。特定の書類だけ試すときは、`python scenarios.py --only 04,05` のように番号で選べます。

申請が続くと、04 章で見た **Textract の呼び出しすぎ（Throttled）と Retry** が起きることがあります。Step Functions のコンソールで、実行のイベントを見てみましょう。

---

## ✅ チェックリスト

- [ ] Validate の Lambda の処理の順番を説明できる
- [ ] `POLICY` の数字が、M-01 のどの節に対応するかを説明できる
- [ ] `python try_rules.py` で 14 件が期待どおりになった
- [ ] 二重提出のチェックを、条件付き書き込みで行う理由を説明できる
- [ ] `python scenarios.py` で 12 件を申請し、期待と結果を比べた
- [ ] 期待と違ったものがあれば、`show.py` で理由を調べた

## 💡 考えてみよう

- 規程が改定され、交際費の上限が 1 人あたり 6,000 円になったとします。何を直し、どう確かめてからデプロイすればよいでしょうか？
- `DUPLICATE_FILE` は自動で差し戻すのに、`DUPLICATE_SUSPECT` は人が確認するようにしているのはなぜでしょうか？

<details>
<summary>解答例</summary>

- `expense_rules.py` の `POLICY["entertainment_per_person"]` を `6_000` にし、コメントの版（M-01 第何版の 4.3 か）も直します。`try_rules.py` の交際費の例（4 人で 24,400 円 = 1 人 6,100 円）は、まだ上限を超えるので REVIEW のままです。上限ちょうど・上限を少し超えるなど、**境目の例を `CASES` に足して** 試してから `npx cdk deploy` します（レイヤーのコードが変わるので、レイヤーとそれを使う Lambda が更新されます）。規程の改定日より前に使った費用に、どちらの上限を使うかも決めておく必要があります。
- 中身のハッシュが同じなら、**同じファイル** であることはほぼ確実なので、機械が自動で判断してかまいません。一方、発行者・日付・合計が同じでも、**同じ店で同じ日に同じ金額の買い物を 2 回した** 可能性があります（例：会議用の飲み物を午前と午後に買った）。また、読み取りの誤りで偶然一致することもあります。そのため、人が書類を見比べて判断します。

</details>

[← 04 読み取りと信頼度](04-read-documents.md) ｜ [目次](../README.md) ｜ [次へ：06 人の確認 →](06-human-review.md)
