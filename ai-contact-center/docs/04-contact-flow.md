# 04 問い合わせフローを読む・試す

[← 03 インフラ構築](03-deploy-infra.md) ｜ [目次](../README.md) ｜ [次へ：05 Lex の音声ボット →](05-lex-bot.md)

## この章のゴール

- 着信のフロー「ほしまめ亭 予約受付」を、**フローデザイナー（図）** と **Flow language（JSON）** の両方で読める
- 管理画面の **チャットをテスト** で、フローを動かして確かめられる
- **Lambda の結果（`$.External`）** と **DynamoDB のお知らせ** で、デプロイし直さずにあいさつを変えられる
- **受付時間** を変えて、オペレーターにつなぐ前の分かれ道を確かめられる
- フローのログ（CloudWatch Logs）で、どのブロックを通ったかを追える

---

## 1. フローの全体

![着信のフロー「ほしまめ亭 予約受付」](../images/inbound-flow.svg)

| 番号 | ブロック（画面の名前） | Flow language の `Type` | 何をするか |
|---|---|---|---|
| (1) | ログ記録動作の設定 | `UpdateFlowLoggingBehavior` | フローのログを CloudWatch Logs に出す |
| (2) | 音声の設定 | `UpdateContactTextToSpeechVoice` | 読み上げの声を Kazuha（ニューラル）にする |
| (3) | 問い合わせ属性 / 言語の設定 | `UpdateContactData` | 問い合わせの言語を `ja-JP` にする（**Lex の `ja_JP` と合わせる**） |
| (4) | イベントフローの設定 | `UpdateContactEventHooks` | オペレーターへのささやきのフローを決める |
| (5)(6) | 記録と分析の動作を設定 | `UpdateContactRecordingAndAnalyticsBehavior` | 録音と Contact Lens（音声 / チャット）を有効にする |
| (7) | AWS Lambda 関数を呼び出す | `InvokeLambdaFunction` | お知らせ入りのあいさつを作る |
| | プロンプトの再生 | `MessageParticipant` | あいさつを読み上げる（チャットではメッセージ） |
| (8) | 顧客の入力を取得する | `ConnectParticipantWithLexBot` | Lex のボットに用件を聞いてもらう |
| (9) | 問い合わせ属性を確認する | `Compare` | Lambda が「人に任せたい」（`escalate`）としたか |
| (10) | 問い合わせ属性を設定する | `UpdateContactAttributes` | オペレーターに渡す情報を保存する |
| (11) | 営業時間を確認する | `CheckHoursOfOperation` | オペレーターの受付時間内か |
| (12) | 作業キューの設定 → キューへ転送 | `UpdateContactTargetQueue` → `TransferContactToQueue` | 予約窓口のキューに入れる |

> [!NOTE]
> (2) の声の設定より前に何かを読み上げると、既定の英語の声（Joanna）になります。また、Lex V2 のボットは、**問い合わせの言語（`$.LanguageCode`）がボットのロケールと合っていないと動きません**。そのため、(2) と (3) をフローの最初の方に置いています。

## 2. フローデザイナーで読む

1. 管理画面で **ルーティング** → **フロー** を開き、**ほしまめ亭 予約受付** を選びます。
2. フローデザイナーが開き、ブロックが線でつながった図が表示されます。ブロックをクリックすると、右側に設定が表示されます。
3. 次のブロックを開いて、設定を確かめましょう。
   - **顧客の入力を取得する**：**Amazon Lex** タブで、ボット `ai-contact-center-bot` とエイリアス `live` が選ばれ、**インテント** に `CheckReservation` などが並んでいる
   - **AWS Lambda 関数を呼び出す**：関数 `ai-contact-center-notice`、タイムアウト 3 秒
   - **営業時間を確認する**：「ほしまめ亭 オペレーター受付時間」

> [!NOTE]
> CDK で作ったフローには、ブロックの位置の情報（`Metadata`）を簡単に付けているだけなので、図が見にくいことがあります。ブロックはドラッグで動かせます。

> [!WARNING]
> フローデザイナーで編集して **公開（Publish）** すると、CDK の定義（`lib/flows.ts`）と中身がずれます。次に `cdk deploy` すると、CDK の定義で **上書き** されます。試しに編集したいときは、**名前を付けて保存**（Save as）で **コピー** を作ってから編集しましょう。本番でも、フローの変更はコード（または書き出した JSON）で管理し、レビューしてから反映するのが基本です。

## 3. Flow language で読む

同じフローを、JSON で読んでみましょう。`tools` フォルダ（venv を有効化）で実行します。

```bash
python show_flow.py
```

```text
フロー「ほしまめ亭 予約受付」（CONTACT_FLOW・ACTIVE） 開始 → enable-logging

[enable-logging] UpdateFlowLoggingBehavior（フローのログを設定）
    パラメータ：{"FlowLoggingBehavior": "Enabled"}
    次へ → set-voice
...
[check-hours] CheckHoursOfOperation（営業時間を確認する）
    パラメータ：{"HoursOfOperationId": "arn:aws:connect:ap-northeast-1:..."}
    もし Equals ['True'] → set-queue
    もし Equals ['False'] → closed
    エラー NoMatchingError → closed
    次へ → closed
```

![Flow language（フローの JSON）の読み方](../images/flow-language.svg)

`--json` を付けると、JSON をそのまま表示します。`infra/lib/flows.ts` を開き、同じブロックがどう書かれているかを見比べましょう。

```typescript
// (11) オペレーターの受付時間か？
{
  Identifier: 'check-hours',
  Type: 'CheckHoursOfOperation',
  Parameters: { HoursOfOperationId: p.hoursArn },
  Transitions: {
    NextAction: 'closed',
    Conditions: [equals('True', 'set-queue'), equals('False', 'closed')],
    Errors: onError('closed', 'NoMatchingError'),
  },
},
```

- `$.` で始まる値は、問い合わせの **動的な値** です。`$.External.greeting` は Lambda の結果、`$.Lex.IntentName` はボットが決めたインテント、`$.Attributes.topic` は (10) で保存した問い合わせ属性です。
- `ConnectParticipantWithLexBot` の `Conditions` には、**インテントの名前**（`Equals` だけ使える）を書きます。どれにも当てはまらないときは `NoMatchingCondition` のエラーになります。
- (5) の音声の録音の設定は、**チャットでは `ChannelMismatch` のエラー** になります。その行き先を (6) のチャットの設定にして、1 つのフローで両方に対応しています。

## 4. チャットをテストで動かす

いよいよ、フローを動かします。最初は **チャット** で、文字のやり取りを確かめます。

1. 管理画面の左のメニューで **チャネル** → **チャットをテスト**（Channels → Test chat）を開きます。
2. **テスト設定**（Test Settings）を開き、**システム設定** の **問い合わせフロー** で **ほしまめ亭 予約受付** を選んで **適用**（Apply）します。
3. 右側のお客様の画面で、チャットのアイコンを押してチャットを始めます。

あいさつとボットの質問が届いたら、次のように入力してみましょう。

```text
ボット：お問い合わせありがとうございます。洋食屋 ほしまめ亭です。
ボット：ご用件をお話しください。予約の確認、予約の変更、営業時間のご案内をお受けできます。…
あなた：営業時間を教えて
ボット：洋食屋 ほしまめ亭の営業時間をご案内します。ランチは11時から14時半、…
ボット：ほかにご用件はありますか？ なければ、以上です、とお話しください。
あなた：以上です
ボット：お問い合わせありがとうございました。失礼いたします。
```

フローの図の (8) → `BusinessHours` → 「ほかにご用件は？」 → `Goodbye` → お礼 → 切断、と進んだことが分かります。

> [!NOTE]
> 「チャットをテスト」の画面の左側にあるオペレーターの画面（CCP）は、**緊急アクセスで入った管理者** のものです。管理者は「ほしまめ亭 予約窓口」のキューを担当していないので、この章では「オペレーター」と入力しても応答しません（受付時間内なら、キューで待ち続けます）。オペレーターは 06 章で作ります。待ち続けているチャットは、お客様の画面の **チャットを終了** で終えてください。

## 5. お知らせでフローの動きを変える

(7) の Lambda は、DynamoDB の `NOTICE` の項目を読んで、あいさつの文を作ります。**フローをデプロイし直さずに**、データを変えるだけであいさつが変わることを確かめましょう。

```bash
python seed_data.py --notice "年末年始は12月30日から1月3日までお休みします。"
```

もう一度「チャットをテスト」でチャットを始めると、あいさつが次のように変わります。

```text
ボット：お問い合わせありがとうございます。洋食屋 ほしまめ亭です。お知らせです。年末年始は12月30日から1月3日までお休みします。
```

`lambda/notice/app.py` を開いて、Lambda が返している値を確かめましょう。

```python
return {"greeting": greeting, "hasNotice": "true" if notice else "false", "channel": channel}
```

フローの `InvokeLambdaFunction` は `ResponseType: STRING_MAP`（文字列だけの平らな辞書）にしているので、返した値は `$.External.greeting` のように使えます。チャットでは「お問い合わせありがとうございます」、音声では「お電話ありがとうございます」と、**チャネル（`Channel`）で言い方を変えている** ことにも注目しましょう。

終わったら、お知らせを消しておきます。

```bash
python seed_data.py --clear-notice
```

## 6. 受付時間を変えて試す

(11) の分かれ道を確かめるため、オペレーターの受付時間を **今の時刻を含まない時間** に変えてデプロイし直します（例：午前 3 時からの 1 分間）。

```bash
cd ../infra
npx cdk deploy -c operatorOpen=03:00 -c operatorClose=03:01
```

デプロイが終わったら（受付時間だけが変わるので数十秒です）、「チャットをテスト」で次のように入力します。

```text
あなた：オペレーターと話したい
ボット：かしこまりました。
ボット：申し訳ございません。ただいまオペレーターの受付時間外です。受付時間は03:00から03:01までです。
```

ボットの `TalkToAgent` → (10) → (11) の `False` → 受付時間外のご案内、と進みました。**ボットの部分は時間に関係なく動き、人につなぐときだけ時間を確かめている** ことが分かります。

確かめたら、`cdk.json` の値（09:00〜21:00）に戻します。

```bash
npx cdk deploy
```

> [!TIP]
> 祝日や臨時休業は、営業時間の **上書き（オーバーライド）**（`CfnHoursOfOperation` の `hoursOfOperationOverrides`、管理画面の **オペレーション時間** の **上書き**）で、日付を指定して変えられます。

## 7. フローのログを見る

フローを通るたびに、どのブロックを通ったかが CloudWatch Logs に残ります。

1. AWS マネジメントコンソールで **CloudWatch** → **ロググループ** を開きます。
2. `/aws/connect/<エイリアス>` を選び、いちばん新しいログストリームを開きます。
3. 1 行が 1 つのブロックです。`ContactFlowModuleType`（ブロックの種類）・`Identifier`・`Results`（結果）などが JSON で並んでいます。

```json
{
  "ContactId": "xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx",
  "ContactFlowName": "ほしまめ亭 予約受付",
  "ContactFlowModuleType": "CheckHoursOfOperation",
  "Identifier": "check-hours",
  "Results": "False",
  "Timestamp": "2026-12-11T06:12:34.567Z"
}
```

> [!TIP]
> **ログのインサイト**（Logs Insights）で、`filter ContactId = "…"` のように 1 件の問い合わせだけを取り出すと、フローの道筋を追いやすくなります。うまく動かないときは、まずここを見ましょう。

---

## ✅ チェックリスト

- [ ] フローデザイナーで「ほしまめ亭 予約受付」を開き、主なブロックの設定を確かめた
- [ ] `show_flow.py` で Flow language の JSON を読み、`Conditions`・`Errors`・`NextAction` の意味を説明できる
- [ ] 「チャットをテスト」で、営業時間の案内からお礼まで流れた
- [ ] `seed_data.py --notice` で、デプロイし直さずにあいさつが変わった
- [ ] 受付時間を変えて、「受付時間外のご案内」になることを確かめ、元に戻した
- [ ] CloudWatch Logs で、フローのログを見た

## 💡 考えてみよう

- (2)(3) の「声と言語の設定」を、(8) のボットの **あと** に移すと、何が起きるでしょうか。
- 「店からのお知らせ」を、フローの中の文字（プロンプト）に直接書かず、Lambda と DynamoDB で読み込むようにしたのはなぜでしょうか。

<details>
<summary>解答例</summary>

- ボットを呼ぶ時点で、問い合わせの言語が既定のまま（`en-US`）なので、**日本語のボット（`ja_JP`）が呼べずにエラー** になります（フローでは `NoMatchingError` → オペレーターへ）。また、あいさつが英語の声（Joanna）で読まれ、日本語がうまく発音されません。設定のブロックは、使う前に置く必要があります。
- お知らせは、臨時休業・季節のメニューなど **頻繁に変わる** ものです。フローに直接書くと、変えるたびにフローの編集・公開（この教材ではデプロイ）が必要で、間違えると問い合わせ全体が止まるおそれがあります。データとして外に出しておけば、**お店の人が管理画面や小さなツールから安全に変えられ**、フローは変えずに済みます。さらに、お客様の電話番号や会員番号で、**一人ひとりに合わせた案内** をする、といった広げ方もできます。

</details>

[← 03 インフラ構築](03-deploy-infra.md) ｜ [目次](../README.md) ｜ [次へ：05 Lex の音声ボット →](05-lex-bot.md)
