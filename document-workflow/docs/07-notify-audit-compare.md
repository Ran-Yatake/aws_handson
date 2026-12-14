# 07 通知・監査ログと、2 つの方式の比較

[← 06 人の確認](06-human-review.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)

## この章のゴール

- Step Functions から **Lambda を使わずに** SES でメールを送るしくみと、送れなかったときの扱いを説明できる
- **監査ログ** に何を残すか・なぜ追記だけにするかを説明できる
- 書類という **個人情報を含むデータ** を、暗号化・アクセス・保存期間の面から守る方法を説明できる
- 方式 A と方式 B を、**正しさ・時間・費用** で比べ、組み合わせの意味を説明できる

---

## 1. メールで知らせる（⑨ Mail…）

`infra/lib/workflow.ts` の `mail()` を開きます。

```ts
const send = tasks.CallAwsService.jsonata(this, stateId, {
  service: 'sesv2',
  action: 'sendEmail',
  iamAction: 'ses:SendEmail',   // IAM のアクション名はサービス名「ses」
  iamResources: [`arn:aws:ses:${Aws.REGION}:${Aws.ACCOUNT_ID}:identity/*`],
  parameters: {
    FromEmailAddress: props.senderEmail,
    Destination: { ToAddresses: [to] },
    Content: { Simple: { Subject: { Data: subject, Charset: 'UTF-8' }, Body: { Text: { Data: body, Charset: 'UTF-8' } } } },
  },
  ...
});
send.addRetry({ errors: ['SesV2.TooManyRequestsException'], ... });      // 送信の速さの上限 → やり直す
send.addCatch(failedAudit, { errors: ['States.ALL'], ... });             // それ以外 → 監査ログに残して先へ
```

- **SDK 統合**（`CallAwsService`）で、SES の API v2 の `SendEmail` を直接呼びます。メールを送るためだけの Lambda は要りません。
- SDK 統合のサービス名は `sesv2`、エラー名は `SesV2.〇〇Exception` の形になります。IAM のアクション名は `ses:SendEmail` なので、`iamAction` で指定しています。
- 件名・本文は JSONata の式（`'[まめ経費] 承認されました: ' & $summary` など）で組み立てます。

> [!IMPORTANT]
> **メールが送れなくても、ワークフローは止めません**。承認・差し戻しという **業務の結果はすでに DynamoDB に書かれている** ので、通知の失敗で申請全体を「失敗」にすると、かえって状態がおかしくなります。送れなかったときは、監査ログに **`NOTIFY_FAILED`**（宛先・エラーの名前・原因）を残して先へ進みます。送れたときは **`NOTIFIED`**（宛先・件名・メッセージ ID）を残します。

### やってみる：検証していない宛先に送る

SES のサンドボックスでは、検証していない宛先には送れません（02 章）。申請の **結果を受け取るメール** に、検証していないアドレス（例：`someone@example.com`）を入れて申請してみましょう。

```bash
python submit.py samples/00_practice_receipt.png --category books --purpose "チームで読む入門書" --email someone@example.com
```

> [!NOTE]
> `00_practice_receipt.png` は 03 章で申請・承認済みなので、この申請は **二重提出で自動で差し戻し** になります。それでも差し戻しのメールを送ろうとするので、メールの失敗を確かめられます。

申請 ID を使って、監査ログを見ます。

```bash
python audit.py <申請 ID>
```

```text
申請 1796880012345-1a2b3c4d の監査ログ（6 件）
2026-12-10T05:12:01.120  星野 まめ子      SUBMITTED            {"category": "books", "purpose": "チームで読む入門書", ...
2026-12-10T05:12:03.481  workflow       PROCESSING_STARTED   {"key":"uploads/1796880012345-1a2b3c4d.png","execution":...
2026-12-10T05:12:19.902  validate       EXTRACTED            {"source": "bedrock", "fields": {"doc_type": "receipt", ...
2026-12-10T05:12:19.950  validate       VALIDATED            {"decision": "AUTO_RETURN", "issues": [{"code": "DUPLICATE_F...
2026-12-10T05:12:20.103  workflow       RETURNED             {"reason":"- [RETURN] 同じファイルが申請 1796878… ですでに提出されています"}
2026-12-10T05:12:20.377  workflow       NOTIFY_FAILED        {"to":"someone@example.com","error":"SesV2.MessageRejectedException",...
```

最後の行が `NOTIFY_FAILED` で、状態は **差し戻し（RETURNED）** のまま正しく終わっていることを確かめましょう。

> [!TIP]
> **SNS で代わりに通知する**：SES を使わず、Amazon SNS のトピックに「確認待ち」を流し、メールの購読で受け取ることもできます（宛先が購読の確認をすれば届く）。申請者ごとに宛先を変えるのは苦手ですが、「経理部の全員に知らせる」ような使い方には向いています（09 章の課題）。

## 2. 監査ログ：だれが・いつ・何をしたか

経費の承認のような業務では、**「その結論に、だれが・いつ・どんな情報で至ったか」** を後から説明できることが大事です。この教材では、申請ごとに、次の出来事を DynamoDB に残しています（`sk` = `AUDIT#<時刻>#…`）。

| action | だれが（actor） | detail に入るもの |
|---|---|---|
| `SUBMITTED` | 申請者 | 費用の種類・目的・ファイルの種類 |
| `PROCESSING_STARTED` | workflow | S3 のキー・実行の名前 |
| `EXTRACTED` | validate | 使った方式・読み取った値・信頼度・時間・トークン数 |
| `VALIDATED` | validate | 行き先・理由の一覧 |
| `REVIEW_REQUESTED` | workflow | 確認が必要な理由 |
| `FIELDS_CORRECTED` | 確認者 | **直す前と後の値** |
| `REVIEW_DECIDED` | 確認者 | 判断・コメント・残っていた理由 |
| `APPROVED` / `RETURNED` / `FAILED` | workflow | 承認した人・差し戻しの理由・エラー |
| `NOTIFIED` / `NOTIFY_FAILED` | workflow | 宛先・件名・メッセージ ID・エラー |

![DynamoDB の項目](../images/data-model.svg)

- 監査ログは **追記するだけ** で、書き換えたり消したりするコードはありません。`sk` に時刻を入れているので、**時刻の順に並びます**。
- ワークフローの監査ログは、Lambda ではなく **DynamoDB の SDK 統合（`DynamoPutItem`）** で書いています。`sk` の最後に **状態の名前** を付けて、同じ時刻でも重ならないようにしています。
- **申請 1 件の出来事を、1 回の Query で時刻の順に取れる** ので、確認画面にもそのまま表示できます。

> [!NOTE]
> この監査ログは「業務の記録」です。AWS の操作の記録（だれがどの API を呼んだか）は **AWS CloudTrail** が残します。本番では、監査ログを **書き換えられない場所**（S3 のオブジェクトロックなど）にも写しておき、DynamoDB のテーブルを消す権限を持つ人でも消せないようにすることがあります（09 章の課題）。

## 3. 書類は個人情報：守り方を考える

領収書・請求書には、**名前・取引先・金額・カード番号の一部・住所** などが写っていることがあります。この教材の設計で、どこで何を守っているかを確かめましょう。

| 観点 | この教材でしていること | 本番で考えること |
|---|---|---|
| **通信の暗号化** | API・S3 は HTTPS だけ（S3 は `enforceSSL`） | 同じ |
| **保存の暗号化** | S3 は S3 マネージドキー（SSE-S3）、DynamoDB は既定の暗号化（AWS 所有のキー） | **KMS のカスタマーマネージドキー** を使うと、鍵の使用の記録（CloudTrail）と、鍵の権限での制御ができる |
| **公開しない** | S3 は **ブロックパブリックアクセス**。書類を見せるときは **数分だけ使える署名付き URL** | 同じ。URL をログやチャットに貼らない |
| **最小の権限** | Lambda ごとに、必要なプレフィックス（`uploads/*`・`extracted/*`）と操作だけ | 確認者ごとに、見てよい部署の申請だけに絞る |
| **保存期間** | S3 のライフサイクルで `retentionDays` 日後に削除。アップロードされなかった申請は TTL で削除 | 経費の書類は **法令（電子帳簿保存法・法人税法など）や社内規程で決められた期間** 残す必要がある。**短すぎても長すぎても問題** |
| **ログ** | Lambda のログには、申請 ID・件数・時間だけを出し、読み取った値は出さない。ロググループは 1 週間で削除 | 同じ。ログに個人情報を出さない |
| **生成 AI** | `jp.` の推論プロファイルで **日本国内** で処理。Bedrock は、入力と出力をモデルの学習に使わない | 社内の規程で、生成 AI に渡してよい情報かを確認する |
| **入力のデータ** | 実在の書類をアップロードしないよう注意（架空の書類だけ） | 撮影の画面で、不要な部分（カード番号など）を写さない案内をする |

> [!CAUTION]
> 学習用に `retentionDays` を **30 日** にしていますが、実際の経費の書類の保存期間は **年単位** です。また、`cdk destroy` でデータが **すべて消える** 設定（`RemovalPolicy.DESTROY`）にしています。本番では、**消してはいけないデータを、スタックの削除で消さない** ように `RETAIN` にし、バックアップ（DynamoDB のポイントインタイムリカバリ・S3 のバージョニング）を有効にします。

## 4. 2 つの方式を比べる

03〜06 章と 05 章の `scenarios.py` で申請した書類（同じファイルを何回か申請したときは、いちばん新しいもの）について、**方式 A（Textract + ルール）** と **方式 B（Bedrock の Claude）** が、それぞれ **正解（`answers.json`）とどれくらい合っていたか** を比べます。

![方式 A と方式 B を比べる](../images/compare-methods.svg)

```bash
python compare.py
```

```text
ファイル                             方式   doc_type   vendor     date    total      tax registra    items   時間(ms)
01_receipt_ok.png                A           ○        ○        ○        ○        ○        ○        ×      1312
                                 B           ○        ○        ○        ○        ○        ○        ○      6120
03_receipt_taxi_hand.jpg         A           ○        ○        ×        ×        ○        ○        ○      1450
                                 B           ○        ○        ○        ○        ○        ○        ○      5480
...
正解した数（全 13 件）
  A: Textract + ルール     doc_type=13  vendor=10  date=11  total=10  tax=11  registration_number=12  items=3  合計 70/91  平均 1,402 ms
  B: Bedrock              doc_type=13  vendor=13  date=13  total=12  tax=12  registration_number=12  items=11  合計 86/91  平均 5,930 ms

使った量: Textract 13 ページ / Bedrock 入力 21,560 トークン・出力 4,670 トークン
費用を見積もるには、公式の料金ページの単価を --textract-per-page などで指定してください。
```

数字は例です。自分の結果を見て、次のことを考えましょう。

- **どの項目で差が出たか**：方式 A は「明細（items）」と「手書き」が苦手なことが多いはずです。ルール（正規表現）は、表の形や言葉が少し違うだけで取りこぼします。
- **時間**：方式 B は、方式 A より数倍の時間がかかることが多いはずです。Parallel で同時に動かしているので、全体の時間は B で決まります。
- **費用**：Textract は **ページ単位**、Bedrock は **トークン単位**（画像は大きさに応じたトークン数になる）で料金が決まります。公式の料金ページで単価を調べ、次のように渡すと、1 件あたりの費用を見積もれます（米ドル）。

```bash
python compare.py --textract-per-page <AnalyzeDocument（表・レイアウト）の 1 ページの料金> --input-per-mtok <入力 100 万トークンの料金> --output-per-mtok <出力 100 万トークンの料金>
```

> [!NOTE]
> 料金の単価は変わるので、スクリプトにも教材にも書いていません。また、`answers.json` の正解は「その書類を描いたときの値」です。正解の比べ方は簡易的です（発行者は一部が一致すれば正解、明細は行の数だけを比べる）。

### なぜ組み合わせるのか

| | A だけ | B だけ | A + B（この教材） |
|---|---|---|---|
| 項目の正しさ | ルールで取りこぼしやすい | 高い | 高い（B の値） |
| 自動で承認してよいかの判断 | 信頼度はあるが、値が違う項目の信頼度になりうる | 信頼度がない | **B の値を A の信頼度で裏付ける** |
| 片方が使えないとき | ― | ― | もう片方で続け、人の確認に回す |
| 費用・時間 | 安く・速い | 高く・遅い | 両方の合計（時間は遅い方） |

「生成 AI は賢いが、自信の度合いが分からない」「OCR は意味は分からないが、どれくらい確かに読めたかは分かる」という、**弱点を補い合う組み合わせ** です。費用を抑えたいときは、「A の信頼度が十分に高く、ルールで項目がそろったときは B を呼ばない」という設計も考えられます（09 章の課題）。

---

## ✅ チェックリスト

- [ ] SDK 統合で SES のメールを送るしくみと、`NOTIFY_FAILED` で先へ進む理由を説明できる
- [ ] 検証していない宛先への申請で、`NOTIFY_FAILED` が監査ログに残ることを確かめた
- [ ] 監査ログの項目と、追記だけにする理由を説明できる
- [ ] 書類を守るための観点（暗号化・公開しない・最小の権限・保存期間・ログ・生成 AI）を説明できる
- [ ] `python compare.py` で 2 つの方式を比べ、組み合わせの意味を説明できる

## 💡 考えてみよう

- 監査ログを DynamoDB のテーブルではなく、**CloudWatch Logs** に出すだけにすると、どんな良い点・困る点があるでしょうか？
- 「方式 B だけで十分に正しく読めるなら、方式 A をやめて費用を下げたい」と言われたら、何を確かめてから判断しますか？

<details>
<summary>解答例</summary>

- 良い点：書くのが簡単（`print` するだけ）で、保存期間をロググループで決められ、CloudWatch Logs Insights で横断的に検索できます。困る点：申請 1 件分の出来事を、画面にすぐ表示するのが難しくなります（ログの検索は遅く、費用もかかる）。また、ロググループの保存期間を過ぎると消えます。業務の記録として **申請と一緒に必ず残したいもの** は DynamoDB に、**調査のための詳しい情報** はログに、と分けるのが一般的です。
- 方式 A は「値の正しさ」だけでなく、「**自動で承認してよいかを決めるための信頼度**」に使っています。A をやめると、自動で承認する基準が「モデルが自信がないと言わなかった」だけになります。やめる前に、①これまでの申請で、B が間違えたのに自動で承認された件がどれくらいあったか（人の確認の結果と比べる）、②B だけで判断したときに、確認に回る件数がどう変わるか、③1 件あたりの費用の差、を測って判断します。

</details>

[← 06 人の確認](06-human-review.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)
