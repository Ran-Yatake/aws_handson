# 05 Lex で音声ボットを作ろう

[← 04 問い合わせフロー](04-contact-flow.md) ｜ [目次](../README.md) ｜ [次へ：06 オペレーター →](06-agent.md)

## この章のゴール

- ボットの **インテント・スロット・サンプル発話・確認プロンプト・フォールバック** を説明できる
- **Lambda のコードフック**（Dialog と Fulfillment）の役割と、返す値（`Delegate`・`ElicitSlot`・`Close`）を説明できる
- コードフックを **AWS を使わずに手元で** 試し、次に **本物のボットと文字で** 話せる
- **コミュニケーションウィジェット** を作ってお客様役のページに置き、**ウェブ通話でボットと話せる**

---

## 1. インテントとスロット

![ボットのインテントとスロット](../images/lex-intents.svg)

| 言葉 | 意味 | この教材の例 |
|---|---|---|
| **インテント** | お客様の **用件** | 予約の確認（`CheckReservation`）、予約の変更（`ChangeReservation`） |
| **サンプル発話** | インテントを見分けるための **言い方の例** | 「予約を確認したい」「予約できているか知りたい」 |
| **スロット** | 用件をかなえるのに **必要な情報** と、その種類（スロットタイプ） | 予約番号（`AMAZON.Number`）、日付（`AMAZON.Date`）、人数 |
| **確認プロンプト** | 実行する前に「よろしいですか？」と確かめる | 「1002 のご予約を、12 月 18 日、3 名様に変更します。よろしいですか？」 |
| **フォールバック** | どのインテントにも当てはまらないとき | `FallbackIntent`（必須）→ オペレーターへ |

`infra/lib/bot.ts` を開き、予約の変更のインテントを読みましょう。

```typescript
{
  name: 'ChangeReservation',
  sampleUtterances: utterances('予約の変更', '予約を変更したい', '人数を変えたい', '予約を{NewDate}に変更したい', ...),
  slots: [reservationNumberSlot, { name: 'NewDate', slotTypeName: 'AMAZON.Date', ... }, { name: 'PartySize', ... }],
  slotPriorities: [{ priority: 1, slotName: 'ReservationNumber' }, { priority: 2, slotName: 'NewDate' }, ...],
  intentConfirmationSetting: {
    promptSpecification: prompt('予約番号{ReservationNumber}のご予約を、{NewDate}、{PartySize}名様に変更します。よろしいですか？'),
    ...
  },
  dialogCodeHook: { enabled: true },      // スロットを聞くたびに Lambda で確かめる
  fulfillmentCodeHook: { enabled: true }, // 最後に Lambda で DynamoDB を更新する
},
```

- サンプル発話の `{NewDate}` のように、**スロットを含む言い方** も登録できます。「予約を来週の金曜日に変更したい」と言えば、インテントと日付が一度に決まります。
- スロットは `slotPriorities` の順に聞きます。すでに埋まっているスロットは聞きません。
- `nluConfidenceThreshold: 0.4`：ボットの **自信（0〜1）** がこれより低いと、`FallbackIntent` になります。

> [!NOTE]
> 「キャンセルしたい」「新しく予約したい」は、あえて **`TalkToAgent`（オペレーター）** のサンプル発話にしています。キャンセルや新規の予約は、お店の都合や席の状況の相談が必要なので、人が受けます（01 章の「考えてみよう」）。

### コンソールで見る

1. AWS マネジメントコンソールで **Amazon Lex** を開き、ボット `ai-contact-center-bot` を選びます。
2. **ボットのバージョン** → **ドラフトバージョン** → **すべての言語** → **日本語（日本）** → **インテント** で、6 つのインテントを確かめます。
3. **エイリアス** → `live` を開き、日本語の言語に **Lambda 関数** `ai-contact-center-bot-hook` が設定されていることを確かめます。

> [!WARNING]
> Lex のコンソールの **テスト** ボタンは、`TestBotAlias`（ドラフト版）を使います。テスト用のエイリアスには Lambda を設定していないので、**予約の照会などの答えが返りません**。この教材では、エイリアス `live` と話す `try_bot.py` を使います（4 節）。コンソールでインテントを編集すると CDK の定義とずれるので、編集はしないでください。

## 2. Lambda のコードフック

![予約の変更の会話と、Lambda のコードフック](../images/lex-dialog.svg)

Lex は、インテントの設定に従って、Lambda（`lambda/bot_hook/app.py`）を 2 つの場面で呼びます。

| 場面（`invocationSource`） | いつ | Lambda がすること | 返す `dialogAction` |
|---|---|---|---|
| `DialogCodeHook` | スロットを 1 つ聞くたび | 予約番号があるか、日付・人数が正しいかを確かめる | 問題なし → `Delegate`（続きは Lex に任せる）、聞き直し → `ElicitSlot`、人に任せる → `Close` |
| `FulfillmentCodeHook` | スロットがそろい、確認で「はい」のあと | DynamoDB を照会・更新して、結果を伝える | `Close`（インテントを終える） |

`app.py` を開いて、予約番号を確かめる部分を読みましょう。

```python
def check_number(event, attrs, intent):
    """予約番号があるかを確かめる。なければ聞き直し、何度もだめならオペレーターへ"""
    number = slot_value(intent, "ReservationNumber")
    ...
    item = get_reservation(number)
    if item:
        attrs["reservationId"] = str(item["reservationId"])
        attrs["customerName"] = str(item["customerName"])
        return item, None
    tries = int(attrs.get("tries", "0")) + 1
    ...
    if tries >= MAX_TRIES:
        return None, escalate(event, attrs, "予約番号が見つからない", f"予約番号{number}のご予約が見つかりませんでした。")
    return None, elicit_slot(event, attrs, "ReservationNumber", f"…もう一度、4 桁の予約番号をお願いします。")
```

- **セッション属性**（`sessionAttributes`）は、会話の間ずっと持ち回るメモです。ここに入れた `reservationId`・`topic`・`escalate` は、Connect のフローから `$.Lex.SessionAttributes.〇〇` で読めます（04 章の (9)(10)）。
- `escalate()` は、`escalate = "true"` と理由（`reason`）を付けてインテントを終えます。フローの (9) がそれを見て、オペレーターにつなぎます。
- 予約の更新は **条件付き書き込み**（`ConditionExpression="attribute_exists(pk) AND #s = :ok"`）です。キャンセル済みの予約を、ボットが勝手に戻すことはありません。

`validate_change()` では、**明日以降・60 日以内・定休日（月曜日）でない** 日付か、**1〜8 名** かを確かめます。9 名以上は、団体の予約として **オペレーターに任せます**。

> [!NOTE]
> Lambda のログには、**インテントの名前と場面だけ** を出し、お客様の発言や名前は出していません（`print(f"intent={name} source={source} ...")`）。ログは多くの人が見られる場所なので、個人情報を書かないのが基本です（07 章）。

## 3. コードフックを手元で試す（AWS を使わない）

`tools/try_bot_local.py` は、Lex が Lambda に渡すイベントを手で作り、DynamoDB の代わりにメモリ上の表を使って、`app.py` の `handler` を呼びます。**AWS を呼ばず、費用もかかりません**。

```bash
python try_bot_local.py
```

```text
=== 3. 予約の変更（定休日・過去の日付は聞き直す → 金曜日・3 名で確定）
- DialogCodeHook      → ElicitSlot(NewDate) 「12月14日（月）は定休日です。別の日付をお願いします。」
- DialogCodeHook      → ElicitSlot(NewDate) 「変更は明日以降の日付でお願いします。何日にされますか？」
- DialogCodeHook      → Delegate
- DialogCodeHook      → Delegate
- FulfillmentCodeHook → Close 「変更しました。ご予約番号1002、豆田様、12月18日（金）の12:00から、3名様で承っております。」
...
=== 4. 予約の変更（12 名 → 団体はオペレーターへ）
- DialogCodeHook      → Close 「8名様を超えるご予約は、担当者が承ります。 オペレーターにおつなぎします。」
    スロット={...} 属性={'topic': '予約の変更', ..., 'escalate': 'true', 'reason': '12名の団体予約'}
```

8 つのシナリオで、`dialogAction` の種類と、セッション属性の変わり方を確かめましょう。`--only 2` のように、1 つだけ流すこともできます。

## 4. 本物のボットと文字で話す

次に、デプロイしたボット（エイリアス `live`）と、**Connect を通さずに** 文字で話します。

```bash
python try_bot.py --say 予約を確認したい 1001
```

```text
あなた：予約を確認したい
  ボット：4 桁の予約番号をお願いします。
  └ インテント=CheckReservation 状態=InProgress 確認=None 次の動き=ElicitSlot スロット={'ReservationNumber': None}
あなた：1001
  ボット：ご予約番号1001、星野様、12月15日（火）の18:00から、2名様で承っております。
  └ インテント=CheckReservation 状態=Fulfilled 確認=None 次の動き=Close スロット={'ReservationNumber': '1001'}
  └ セッション属性={'channel': 'TRY_BOT', 'topic': '予約の確認', 'reservationId': '1001', 'customerName': '星野'}
```

`python try_bot.py` だけで実行すると、対話モードになります。次の言い方を試してみましょう。

| 試す言い方 | 期待する動き |
|---|---|
| 「予約を来週の金曜日に変更したい」→「1002」→「3 人」→「はい」 | `ChangeReservation`。日付が最初から埋まり、確認のあと更新される |
| 「人数を変えたい」→「1001」→「月曜日」 | 定休日なので日付を聞き直す |
| 「予約の確認」→「9999」→「8888」 | 2 回見つからないので `escalate=true` |
| 「駐車場はありますか」 | `FallbackIntent`（自信が低い） |

`python seed_data.py --list` で、ボットが変更した予約の **更新者（`bot`）** と日付・人数を確かめましょう。

> [!TIP]
> 「予約を変えたい」のように、サンプル発話と少し違う言い方でも当てはまるかを試し、当てはまらなかった言い方は、`bot.ts` のサンプル発話に足してデプロイし直すと、ボットが育っていきます。新しいバージョンができ、エイリアス `live` が自動で切り替わります。

## 5. ウィジェットを作って、お客様役のページに置く

ここからは **音声** です。Connect の **コミュニケーションウィジェット** を作り、お客様役のページ（⑩ の CloudFront）に置きます。

1. 管理画面で **チャネル** → **コミュニケーションウィジェット**（Channels → Communication widgets）を開き、**ウィジェットを追加** を選びます。
2. **ステップ 1（通信オプション）**
   - 名前：`hoshimame-widget`
   - **チャットを追加** と **ウェブ通話を追加** にチェックを入れ、それぞれの **問い合わせフロー** に **ほしまめ亭 予約受付** を選びます。
   - ビデオと画面共有は **使わない**（オフ）にします。
3. **ステップ 2（カスタマイズ）**：ボタンの色やヘッダーの文字（例：「ほしまめ亭 お問い合わせ」）を好きに決めます。
4. **ステップ 3（ドメイン）**
   - **ドメインを追加** に、03 章の出力 `SiteUrl`（`https://dxxxxxxxxxxxxx.cloudfront.net`、最後の `/` は付けない）を入れます。
   - **ウィジェットのリクエストにセキュリティを追加** は、学習用に **いいえ** を選びます。
5. 保存すると、ウィジェットの **コード**（`<script type="text/javascript"> … </script>`）が表示されます。**コピー** して、`web/widget-snippet.html` という名前のファイルに貼り付けて保存します。
6. `tools` フォルダで、コードをお客様役のページに置きます。

```bash
python publish_widget.py
```

```text
widget.js を置きました（1234 文字）。
お客様役のページ：https://dxxxxxxxxxxxxx.cloudfront.net  を開き、右下のボタンを押してください。
```

> [!WARNING]
> **学習用の簡略化**：ウィジェットの **セキュリティ（JWT）を「いいえ」** にしたので、お客様役のページを開ければ、だれでもあなたの Connect にウェブ通話・チャットをかけられます（費用もかかります）。URL を人に教えないでください。本番では **「はい」** にして、自社の Web サーバーが発行した **JWT（署名付きのトークン）** があるときだけ問い合わせを受け付け、会員番号などを安全に問い合わせ属性として渡します。

> [!NOTE]
> `web/widget-snippet.html` は `.gitignore` に入れてあり、`cdk deploy` でも S3 に置かれません。`publish_widget.py` が `<script>` の中身だけを取り出して `widget.js` として S3 に置き、`web/index.html` がそれを読み込みます。

## 6. ウェブ通話でボットと話す

1. **ヘッドセット** をつけ、ブラウザで `SiteUrl` を開きます。「ウィジェットの状態」が **読み込みました** になっていることを確かめます。
2. 右下のボタンを押し、**ウェブ通話**（電話のアイコン）を選びます。ブラウザに **マイクの使用の許可** を聞かれたら、**許可** します。
3. Kazuha の声で「お電話ありがとうございます。洋食屋 ほしまめ亭です。」と聞こえたら成功です。
4. ボットに話しかけます。

| 話す例 | 期待する動き |
|---|---|
| 「予約の確認をしたいです」→「せんいち」（1001） | 予約の内容を読み上げる →「ほかにご用件はありますか？」 |
| 「営業時間を教えてください」 | 営業時間の案内 |
| 「以上です」 | お礼を言って切れる |

5. 終わったら、ウィジェットの **通話を終了** を押します。**つないだまま放置しない** でください（分数で費用がかかります）。

> [!TIP]
> **数字の聞き取り**：予約番号は「せんいち」「いちぜろぜろいち」のどちらでも試してみましょう。うまく聞き取れないときは、ゆっくり区切って話すと改善することがあります。それでも難しい場合は、同じ流れを **チャット**（ウィジェットのチャット、または「チャットをテスト」）で確かめれば十分です。音声の認識の結果は、次の 7 節の会話ログで確かめられます。

> [!NOTE]
> 電話でもウェブ通話でも、Connect の中では **同じ「音声（VOICE）」の問い合わせ** です。お知らせのあいさつが「お電話ありがとうございます」になっているのは、Lambda が `Channel` を見て言い方を変えているからです。

## 7. ボットの会話ログを見る

⑦ のエイリアスの設定で、ボットの会話（文字）を CloudWatch Logs に出しています。

1. **CloudWatch** → **ロググループ** → `/aws/lex/ai-contact-center-bot` を開きます。
2. ログのイベントの `inputTranscript`（ボットが聞き取った文字）・`interpretations`（インテントの候補と自信）を確かめます。

音声で聞き間違えたときは、`inputTranscript` が「せんいち」→「1001」になっているか、「線一」のような別の文字になっているかを見ると、原因が分かります。

> [!CAUTION]
> 会話ログには、お客様の発言がそのまま残ります。実習では架空の内容だけを話し、本番では保存期間・見られる人を絞り、必要なら **スロットの値を難読化**（`obfuscationSetting`）します。

---

## ✅ チェックリスト

- [ ] インテント・スロット・サンプル発話・確認プロンプト・フォールバックを説明できる
- [ ] `DialogCodeHook` と `FulfillmentCodeHook` の違いと、`Delegate`・`ElicitSlot`・`Close` を説明できる
- [ ] `try_bot_local.py` で 8 つのシナリオを流した
- [ ] `try_bot.py` で本物のボットと話し、予約の変更が DynamoDB に反映された
- [ ] ウィジェットを作って `publish_widget.py` で置き、ウェブ通話でボットと話せた
- [ ] Lex の会話ログで、聞き取った文字を確かめた

## 💡 考えてみよう

- 日付や人数の **検証** を、Lex の設定（スロットタイプ）ではなく Lambda のコードで行うのはなぜでしょうか。
- ボットが予約を **変更する前に、確認プロンプトで「よろしいですか？」と聞く** のはなぜでしょうか。確認しない方がよい場面はありますか。

<details>
<summary>解答例</summary>

- スロットタイプ（`AMAZON.Date`）は「日付として読めるか」しか分かりません。「明日以降か」「定休日でないか」「予約がある番号か」「9 名以上は人へ」といった **お店のルール** は、データ（DynamoDB）や今日の日付を見ないと決められないので、コードで書きます。コードにしておけば、`try_bot_local.py` のように **手元でテスト** もできます。
- 音声の聞き間違い（「にじゅうにち」と「にじゅうよっか」など）や、お客様の言い間違いのまま、**取り消しにくい変更** をしてしまうのを防ぐためです。確認で正しい内容を声で返すことで、お客様が気づけます。逆に、予約の確認や営業時間の案内のように **何も変えない** 用件では、確認は手間を増やすだけなので不要です。

</details>

[← 04 問い合わせフロー](04-contact-flow.md) ｜ [目次](../README.md) ｜ [次へ：06 オペレーター →](06-agent.md)
