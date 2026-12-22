# 06 SNS で通知とファンアウト

[← 05 Lambda で処理](05-lambda-consumer.md) ｜ [目次](../README.md) ｜ [次へ：07 答え合わせ（CDK） →](07-cdk.md)

## この章のゴール

- SNS のトピック `shioridou-order-events` を作り、**メールの購読** で通知を受け取った
- **SNS → 3 つの SQS キュー** への **ファンアウト** を作り、1 回の発行で 3 つの係に注文が届いた
- **raw メッセージ配信** のオン・オフで、キューに届く中身の違いを見た
- **フィルターポリシー** で、「会員の注文だけ」「高額の注文だけ」を届けた
- 1 つの係（在庫引当）を止めても、ほかの係が止まらないことを確かめた

---

## 1. SNS とファンアウト

**Amazon SNS（Simple Notification Service）** は、**トピック** に発行（Publish）されたメッセージを、**購読している相手全員に配る**（プッシュする）サービスです。購読の相手（**プロトコル**）には、次のようなものがあります。

| プロトコル | 届け先 | この教材では |
|---|---|---|
| **Eメール**（Email／Email-JSON） | メールアドレス | 店長に高額注文を知らせる |
| **Amazon SQS** | SQS のキュー | 在庫引当・メール通知・ポイントのキュー |
| **AWS Lambda** | Lambda 関数 | （使わない） |
| HTTP/HTTPS・SMS・Amazon Data Firehose など | Web のエンドポイント・携帯電話など | （使わない） |

SNS は **メッセージをためておきません**。届け先が受け取れないときは、決まった回数だけ再試行します。そこで、**SNS の先に SQS のキューを置き**、各係が自分のペースで取りに行けるようにするのが定番の形です。これを **ファンアウト**（扇のように広げる）と呼びます。

![SNS → 複数の SQS へのファンアウト](../images/sns-fanout.svg)

## 2. トピックを作り、メールで受け取る

### 2-1. トピックを作る

1. コンソールの検索欄で `SNS` を開き、左のメニューの **トピック**（Topics）→ **トピックの作成**（Create topic）を押します。
2. 次のように入力します。

   | 項目 | 入力・選択する値 |
   |---|---|
   | タイプ（Type） | **スタンダード**（Standard） |
   | 名前（Name） | `shioridou-order-events` |
   | 表示名（Display name） | `Shioridou`（メールの差出人の名前に使われる） |

3. **暗号化**・**アクセスポリシー** などは既定のまま、タグ `Project` = `sqs-sns-decoupling` を付けて **トピックの作成** を押します。

> [!NOTE]
> SNS にも **FIFO トピック** があります（名前が `.fifo` で終わり、購読できるのは主に SQS の FIFO キュー）。順序と重複排除が必要なファンアウトでは、**SNS FIFO → SQS FIFO** の組み合わせにします。

### 2-2. メールの購読を作る

1. トピックの画面の **サブスクリプションの作成**（Create subscription）を押します。
2. **プロトコル** は **Eメール**（Email）、**エンドポイント** は **自分のメールアドレス**（例：`you@example.com` のところに自分のアドレス）を入れます。
3. **サブスクリプションの作成** を押します。状態が **確認保留中**（Pending confirmation）になります。
4. 届いたメール（件名は「AWS Notification - Subscription Confirmation」）を開き、**Confirm subscription** のリンクを押します。
5. コンソールで、状態が **確認済み**（Confirmed）になったことを確かめます（画面を更新）。

> [!TIP]
> メールが届かないときは、**迷惑メールのフォルダ** を見てください。それでも届かなければ、購読を選んで **確認のリクエスト**（Request confirmation）を押すと、もう一度送られます。

### 2-3. メッセージを発行してみる

1. トピックの画面で **メッセージの発行**（Publish message）を押します。
2. **件名** に `しおり堂 テスト`、**メッセージ本文** に `古本市のお知らせのテストです。` と入れて、**メッセージの発行** を押します。
3. 数秒〜数十秒で、自分のメールアドレスに届くことを確かめます。

## 3. 3 つのキューで購読する（ファンアウト）

### 3-1. メール通知とポイントのキューを作る

SQS の画面で、次の 2 つの **標準キュー** を作ります。**メッセージ受信待機時間** は **20 秒** にし、ほかは既定のまま、タグ `Project` = `sqs-sns-decoupling` を付けます。

| 名前 | 係 |
|---|---|
| `shioridou-mail-queue` | メール通知の係（お客さんにお礼のメールを送る係のつもり） |
| `shioridou-points-queue` | ポイントの係 |

> [!NOTE]
> この 2 つのキューを受け取るのは、あなたの PC の `receive_orders.py` です（係のプログラムの代わり）。本番では、それぞれに Lambda や ECS のプログラムを付け、DLQ も設定します（09 章の発展課題）。

### 3-2. キューからトピックを購読する

SNS が SQS のキューに送るには、**キューの側で「このトピックからの送信を許可する」アクセスポリシー** が必要です。SQS の画面から購読すると、このポリシーを **自動で** 付けてくれます。

1. SQS の画面で `shioridou-stock-queue` を開きます。
2. **SNS サブスクリプション**（SNS subscriptions）タブ → **Amazon SNS トピックにサブスクライブ**（Subscribe to Amazon SNS topic）を押します。
3. トピックに `shioridou-order-events` を選び、**保存** を押します。
4. 同じように、`shioridou-mail-queue` と `shioridou-points-queue` でも購読します。
5. `shioridou-mail-queue` の **アクセスポリシー**（Access policy）タブを開くと、次のようなポリシーが追加されています。

   ```json
   {
     "Effect": "Allow",
     "Principal": { "Service": "sns.amazonaws.com" },
     "Action": "sqs:SendMessage",
     "Resource": "arn:aws:sqs:ap-northeast-1:123456789012:shioridou-mail-queue",
     "Condition": { "ArnLike": { "aws:SourceArn": "arn:aws:sns:ap-northeast-1:123456789012:shioridou-order-events" } }
   }
   ```

   「**SNS というサービスが、このトピックから送るときだけ**、このキューに送ってよい」という意味です（`123456789012` のところは自分のアカウント ID）。

> [!IMPORTANT]
> SNS の画面から「プロトコル：Amazon SQS」で購読を作った場合は、**このアクセスポリシーは自動では付きません**。購読は「確認済み」なのに、キューにメッセージが届かない……というよくある失敗の原因です（09 章のトラブルシューティング）。また、キューを **SSE-KMS**（自分で作った KMS のキー）で暗号化している場合は、**KMS のキーポリシーでも SNS に使用を許可** する必要があります。この教材のキューは SSE-SQS なので不要です。

SNS の画面のトピックの **サブスクリプション** タブで、**3 つの SQS** と **1 つのメール** の購読が並んでいることを確かめます。

### 3-3. raw メッセージ配信のちがいを見る

1. スクリプトから、トピックに注文を 1 件発行します。

   ```bash
   python send_orders.py --topic shioridou-order-events --count 1 --start 6001
   ```

2. メール通知のキューを受信します。

   ```bash
   python receive_orders.py --queue shioridou-mail-queue --rounds 1
   ```

   ```text
   [1] 1 件を受信（0.2 秒）
       SO-6001  BK-102  ねこと月夜の文房具店  980 円  受信回数=1
           本文=SNS の封筒つき（raw ではない）  メッセージ属性=なし
   ```

   本文が、注文の JSON ではなく、**SNS の封筒**（`Type`・`MessageId`・`TopicArn`・`Message`・`MessageAttributes` などを持つ JSON）になっています。スクリプトは、封筒の `Message` から注文を取り出して表示しています。

3. 封筒なしで届けるように変えます。SNS の画面で、トピックの **サブスクリプション** タブから、**3 つの SQS の購読** をそれぞれ選んで **編集** を押し、**raw メッセージ配信を有効にする**（Enable raw message delivery）をオンにして保存します。
4. もう一度発行して、受信します。

   ```bash
   python send_orders.py --topic shioridou-order-events --count 1 --start 6002
   python receive_orders.py --queue shioridou-mail-queue --rounds 1
   ```

   ```text
           本文=そのまま  メッセージ属性={'amount': '980', 'member': 'true'}
   ```

   今度は、**注文の JSON がそのまま** 本文になり、SNS のメッセージ属性が **SQS のメッセージ属性** として届きます。

> [!NOTE]
> 在庫引当の Lambda のコードは、封筒つきでも、raw でも動くように書いてあります（`parse_order` 関数）。ただし、**受け取る側のコードは、どちらで届くかに合わせて作る** 必要があるので、ふつうはどちらかに決めておきます。この教材では **raw** にそろえます。

ポイントのキューにも、2 件届いています（`--rounds 1` で受け取って片付けておきましょう）。

```bash
python receive_orders.py --queue shioridou-points-queue --rounds 1
```

## 4. フィルターポリシーで、届ける注文を選ぶ

![メッセージフィルタリング](../images/message-filtering.svg)

いまは、すべての購読に、すべての注文が届きます。でも、

- **ポイントの係** は、**会員の注文だけ** 受け取りたい
- **店長のメール** は、**5,000 円以上の高額の注文だけ** 受け取りたい

ことがわかりました。購読ごとに **フィルターポリシー** を付けると、条件に合うメッセージだけが届きます。`send_orders.py` は、発行のときに **メッセージ属性** として `amount`（金額・Number）と `member`（会員か・String の `true`/`false`）を付けています。

### 4-1. ポイントのキュー：会員だけ

1. SNS の画面で、トピックの **サブスクリプション** タブから、`shioridou-points-queue` の購読を選んで **編集** を押します。
2. **サブスクリプションフィルターポリシー**（Subscription filter policy）を **オン** にし、**フィルターポリシーの範囲** を **メッセージ属性**（Message attributes）にして、次の JSON を入れます。

   ```json
   {
     "member": ["true"]
   }
   ```

3. **変更の保存** を押します。

### 4-2. メールの購読：5,000 円以上だけ

同じように、**メールの購読** を編集し、次のフィルターポリシーを付けます。

```json
{
  "amount": [{ "numeric": [">=", 5000] }]
}
```

> [!NOTE]
> フィルターポリシーの変更が効くまで、**数分** かかることがあります（執筆時点の公式ドキュメントでは、最大 15 分ほど）。すぐに試して期待どおりにならないときは、少し待ってからもう一度試してください。

### 4-3. 確かめる

1. 注文を 20 件発行します（1 件はわざと失敗する本）。

   ```bash
   python send_orders.py --topic shioridou-order-events --count 20 --fail 1 --start 7001
   ```

   表示された注文のうち、**会員=はい** の数と、**5,000 円以上** の数を数えておきます。

2. それぞれのキューを見ます。

   ```bash
   python queue_status.py
   ```

   | キュー | 届く数 |
   |---|---|
   | `shioridou-stock-queue` | 20 件（Lambda がすぐ処理するので、0 に見えることも。BK-999 の 1 件は、数分後に DLQ へ） |
   | `shioridou-mail-queue` | **20 件** |
   | `shioridou-points-queue` | **会員の注文の数だけ** |

3. ポイントのキューを受け取って、全部が `member` = `true` であることを確かめます。

   ```bash
   python receive_orders.py --queue shioridou-points-queue
   ```

4. 自分のメールに、**5,000 円以上の注文の分だけ** メールが届いていることを確かめます（本文は注文の JSON です）。
5. メール通知のキューも受け取って、空にしておきます。

   ```bash
   python receive_orders.py --queue shioridou-mail-queue
   ```

> [!TIP]
> フィルターポリシーは、`"member": ["true"]` のような **完全一致** のほかに、**数値の範囲**（`numeric`）、**前方一致**（`prefix`）、**否定**（`anything-but`）、**属性があるか**（`exists`）などが書けます。**フィルターポリシーの範囲** を **メッセージ本文**（MessageBody）にすると、属性ではなく、本文の JSON の中身で選ぶこともできます。

## 5. 1 つの係が止まっても、ほかは止まらない

最後に、01 章の困りごと（「1 つが止まると、注文まで止まる」）が解決したかを確かめます。

1. 在庫引当の係を止めます。Lambda の画面で `shioridou-stock-worker` → **設定** → **トリガー** で SQS のトリガーにチェックを付け、**編集** → **トリガーをアクティブ化** を **オフ** にして保存します（または、トリガーを選んで **無効化**）。
2. 注文を 10 件発行します。

   ```bash
   python send_orders.py --topic shioridou-order-events --count 10 --start 8001
   ```

   **注文受付（発行）は、エラーにならずにすぐ終わります**。

3. `python queue_status.py` を見ると、`shioridou-stock-queue` に **10 件たまって** います。メール通知のキューやポイントのキューには、いつもどおり届いています。

   ```bash
   python receive_orders.py --queue shioridou-mail-queue
   ```

4. 在庫引当の係を直します。トリガーを **オン**（有効化）に戻します。
5. 1〜2 分待つと、たまっていた 10 件が処理され、`shioridou-stock-queue` が **0** になります（CloudWatch Logs でも確かめましょう）。

> [!IMPORTANT]
> これが **疎結合** の効果です。在庫引当が止まっている間も、**注文は受け付けられ、ほかの係は動き続け**、注文は **キューで待っていて、なくならない**（保持期間の間）。直れば、**たまった分から自動で処理** されます。

最後に、ポイントのキューも空にしておきます。

```bash
python receive_orders.py --queue shioridou-points-queue
```

---

## ✅ チェックリスト

- [ ] トピック `shioridou-order-events` を作り、メールの購読を **確認済み** にした
- [ ] 3 つのキュー（stock・mail・points）が、SQS の画面からトピックを購読し、アクセスポリシーが付いたことを確かめた
- [ ] raw メッセージ配信のオン・オフで、本文の違い（SNS の封筒）を見た
- [ ] ポイントのキューに「会員だけ」、メールに「5,000 円以上だけ」のフィルターポリシーを付け、期待どおりに届いた
- [ ] Lambda のトリガーを止めても、発行とほかのキューは止まらず、戻したらたまった注文が処理された

## 💡 考えてみよう

- 「ポイントの係」用に、**SNS → Lambda** を直接つなぐ方法もあります。**SNS → SQS → Lambda** と比べて、どんな違いがあるでしょうか。
- しおり堂が、新しく「**おすすめの本を計算する係**」を作ることになりました。いまの構成に、どう追加すればよいでしょうか。注文受付のプログラムは変える必要がありますか。

<details>
<summary>解答例</summary>

- **SNS → Lambda** は構成が簡単ですが、SNS はメッセージをためておかないので、Lambda が長く失敗し続けると、SNS の再試行が終わったところで **メッセージを失う** ことがあります（購読に **DLQ** を設定すれば残せます）。**SNS → SQS → Lambda** なら、キューに **最大 14 日** ためておけ、**バッチ処理**・**最大同時実行数** による流量の調整・**キューの DLQ と redrive** が使えます。急な増加に強く、障害のときに注文を失いにくいのは、SQS を間に入れる形です。
- **新しい SQS のキューを作り、`shioridou-order-events` を購読するだけ** です（必要ならフィルターポリシーも）。注文受付は「トピックに発行する」だけなので、**変える必要はありません**。これがファンアウトのよいところです。

</details>

## 📝 SAA 試験のポイント

- **SNS + SQS のファンアウト**：1 回の発行で、複数のキューに **同じメッセージのコピー** を届ける。受け取り側は独立して、自分のペースで処理できる。
- SNS から SQS に送るには、**キューのアクセスポリシーで `sns.amazonaws.com` に `sqs:SendMessage` を許可**（`aws:SourceArn` でトピックを限定）。SSE-KMS のキューなら **KMS のキーポリシー** も必要。
- **フィルターポリシー** で、購読ごとに受け取るメッセージを選べる（メッセージ属性または本文）。受け取る側で捨てるより、**無駄な配信と処理が減る**。
- **raw メッセージ配信** をオンにすると、SQS・HTTP などに **SNS の封筒なしで** 本文だけが届く。
- 順序と重複排除が必要なファンアウトは **SNS FIFO トピック → SQS FIFO キュー**。SNS の購読にも **DLQ**（配信できなかったメッセージの保管）を設定できる。

[← 05 Lambda で処理](05-lambda-consumer.md) ｜ [目次](../README.md) ｜ [次へ：07 答え合わせ（CDK） →](07-cdk.md)
