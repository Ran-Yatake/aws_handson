# 06 DynamoDB と AppSync Events で配信しよう

[← 05 Flink で処理](05-flink.md) ｜ [目次](../README.md) ｜ [次へ：07 ダッシュボード →](07-dashboard.md)

## この章のゴール

- writer Lambda が、Flink の結果を **配信して保存する** しくみを説明できる
- **最新値を上書きするテーブル** と **履歴を追加するテーブル** の設計の違いを説明できる
- **AppSync Events** と **GraphQL サブスクリプション** の違いを説明できる
- 発行は IAM、購読は API キーと **認証を分ける理由** を説明できる

> [!IMPORTANT]
> この章では、`ticker.py` と Flink のアプリ（`RUNNING`）が動いている必要があります。止めている場合は、04 章の手順 3 と 05 章の手順 7 で起動してください。

---

## 1. writer Lambda の流れ

`lambda/market/writer.py` を開いてみましょう。

```python
def handler(event, context):
    # 1. デコードして分ける
    for record in event.get("Records", []):
        data = json.loads(base64.b64decode(record["kinesis"]["data"]))
        if data.get("kind") == "tick":
            data["arrival_ms"] = int(record["kinesis"]["approximateArrivalTimestamp"] * 1000)
            ticks.append(data)
        elif data.get("kind") == "ma":
            mas.append(data)

    # 2. 配信
    events_client.publish("/market/prices", [{"ticks": ticks, "mas": mas}])
    if alerts:
        events_client.publish("/market/alerts", alerts)

    # 3. 保存
    save_latest(ticks, mas)
    save_alerts(alerts)
```

1. Kinesis のレコードは **base64** で届くので、デコードして JSON に戻します。`approximateArrivalTimestamp` は、そのレコードが signals ストリームに **届いた時刻** です（遅延の計測用に `arrival_ms` として残します）。
2. **先に配信** してから、
3. **後で保存** します。

> [!TIP]
> 「保存してから配信」の順にすると、DynamoDB への書き込みの時間だけ画面への表示が遅れます。今回は **画面の速さを優先** して、配信を先にしています。そのかわり、配信が失敗しても保存は続けるように、配信のエラーはログに出すだけにしています（リアルタイム表示は「ベストエフォート」）。

ログも見てみましょう。

```bash
aws logs tail /aws/lambda/market-dashboard-writer --since 5m
```

```text
受信: tick 6 件 / ma 0 件 / アラート 0 件
受信: tick 12 件 / ma 6 件 / アラート 0 件
```

## 2. DynamoDB のテーブル設計

![DynamoDB の 2 つのテーブル](../images/dynamodb-tables.svg)

### latest：最新値を「上書き」するテーブル

```python
latest_table.update_item(
    Key={"symbol": t["symbol"]},
    UpdateExpression="SET #n = :n, price = :p, prevPrice = :pp, changePct = :c, eventMs = :e",
    ExpressionAttributeNames={"#n": "name"},  # name は DynamoDB の予約語なので別名を使う
    ...
)
```

- キーは銘柄の記号 `symbol` だけです。同じキーに何度も書くので、**項目の数はいつも 6 件** のままです。
- **`UpdateItem`** は、指定した属性だけを書き換えます。価格（tick から）と移動平均（ma から）を別々の `UpdateItem` で更新しているので、**お互いを上書きしません**（`PutItem` だと項目がまるごと置き換わり、片方が消えてしまいます）。
- 1 回の呼び出しに同じ銘柄のティックが何件あっても、**一番新しい 1 件だけ** を書きます。書き込みの回数が減り、料金の節約になります。

### alerts：履歴を「追加」するテーブル

| キー | 値の例 | 役割 |
|---|---|---|
| パーティションキー `day` | `2026-12-08` | 日付ごとにまとめる |
| ソートキー `sk` | `1796700000500#MOCHI` | 13 桁の時刻 + 記号。**時刻の順に並ぶ** |

snapshot Lambda は、「今日の `day` を、ソートキーの **降順** で 20 件」という **Query** で、新しいアラートから順に取り出します（`ScanIndexForward=False`）。

- 項目には **`expiresAt`**（今から 24 時間後の時刻）を入れています。03 章で設定した **TTL** によって、この時刻を過ぎた項目は DynamoDB が自動で削除します（削除は時刻ちょうどではなく、少し遅れることがあります）。
- 書き込みは **`batch_writer`** でまとめて行っています。

> [!NOTE]
> パーティションキーを日付にすると、その日のアラートが 1 つのパーティションに集中します。今回の量（1 分に 1〜2 件）なら問題ありませんが、大量に書き込む本番では、キーを分散させる工夫が必要です。

### コンソールで確認する

1. **DynamoDB** → **項目を探索** → `market-dashboard-latest` を選びます。6 銘柄の項目があり、ページを更新するたびに `price` が変わっていれば成功です。
2. `market-dashboard-alerts` も選んでみましょう。`ticker.py` で急騰・急落を起こすと、項目が増えます。

CLI でも確認できます。

```bash
aws dynamodb scan --table-name market-dashboard-latest --query "Items[].[symbol.S, price.N, ma.N]" --output table
```

## 3. AppSync Events と GraphQL サブスクリプション

![AppSync の 2 つのリアルタイム配信](../images/appsync-compare.svg)

AWS AppSync には、ブラウザにリアルタイムにデータを届ける方法が 2 つあります。

| | GraphQL API のサブスクリプション | AppSync Events |
|---|---|---|
| しくみ | GraphQL の **mutation**（データの変更）が実行されたら、購読者に通知する | **チャネル** に発行 (publish) すると、購読者全員に届く（Pub/Sub） |
| 準備するもの | スキーマ、リゾルバー、データソース | チャネル名前空間だけ |
| 送る側 | mutation を呼ぶ（GraphQL の形にそろえる） | HTTP の POST、または WebSocket で publish |
| 受ける側 | GraphQL のクライアント（Amplify ライブラリなど）が便利 | 素の WebSocket で書ける |
| 得意なこと | アプリのデータの読み書きと、その変更の通知 | 株価・スコア・チャットなど、**大勢への一斉配信** |

この教材では、次の理由で **AppSync Events** を選んでいます。

1. やりたいことは「計算済みの結果を、見ている人全員に流す」だけで、GraphQL のスキーマは必要ない
2. Lambda から HTTP の POST 1 回で発行できる
3. ブラウザ側は、ライブラリやビルドなしの **素の WebSocket** で書ける（07 章）

一方で、AppSync Events には「開いた瞬間の状態を取り出す」機能（GraphQL の query にあたるもの）がありません。そのため、初期表示用に **snapshot Lambda の関数 URL** を別に用意しています。

> [!NOTE]
> AppSync Events には、チャネル名前空間に **イベントハンドラー**（発行・購読のときに動く小さな JavaScript）を付けて、イベントを加工したり、絞り込んだりする機能もあります（09 章の発展課題）。

## 4. チャネルと認証の分け方

### チャネル

チャネルは `/market/prices` のように、`/` で区切った名前です。最初の部分（`market`）が、03 章で作った **チャネル名前空間** です。

| チャネル | 流れるもの | 発行する頻度 |
|---|---|---|
| `/market/prices` | ティックと移動平均（writer の 1 回の呼び出し分をまとめて 1 イベント） | 1 秒に数回 |
| `/market/alerts` | 急騰・急落のアラート（1 件 1 イベント） | ときどき |

1 回の発行で送れるイベントは **5 個まで** です。`events_client.py` は、それを超える場合に 5 個ずつに分けて送っています。

### 発行は IAM、購読は API キー

```python
request = AWSRequest(method="POST", url=URL, data=body, headers={...})
SigV4Auth(_session.get_credentials().get_frozen_credentials(), "appsync", REGION).add_auth(request)
```

`events_client.py` は、Lambda の IAM ロールの認証情報で、リクエストに **SigV4 の署名** を付けてから `https://…/event` に POST しています。

| 操作 | 認証 | 誰ができる？ |
|---|---|---|
| 発行 (publish) | **IAM** | `grantPublish` した writer Lambda だけ |
| 購読 (subscribe) | **API キー** | API キーを知っている人（ブラウザ） |

API キーは、HTML に書いてブラウザに渡すので、**誰でも見られる** ものだと考えます。もし発行も API キーで許可していると、API キーを知った人が **偽の株価やアラートを流せて** しまいます。そこで、発行は IAM に限定しています。

> [!WARNING]
> この教材では、学習用に **API キーで購読** できるようにしています。API キーを知っている人は、誰でも株価の配信を受け取れます。本番では、購読にも **Cognito のユーザープール** や **Lambda オーソライザー** を使い、ログインした人だけが受け取れるようにします。

## 5. コンソールで配信をのぞいてみる

AppSync のコンソールには、Event API を試せる画面があります。

1. **AppSync** → `market-dashboard-events` → **Pub/Sub エディタ** を開きます。
2. **購読 (Subscribe)** の欄で、認証に **API キー** を選び、チャネルに `/market/prices` を入れて **購読** をクリックします。
3. 1 秒に数回、`{"ticks": [...], "mas": [...]}` のイベントが流れてくれば成功です。
4. 次に、**発行 (Publish)** の欄で、認証に **API キー** を選び、チャネル `/market/prices` に何かイベントを発行してみましょう。**権限がないエラー** になるはずです。これが「発行は IAM だけ」の効果です。

> [!NOTE]
> コンソールの画面の名前や配置は、変わることがあります。見つからない場合は、Event API の画面のタブを順に開いて探してください。

---

## ✅ チェックリスト

- [ ] writer のログで、`受信: tick … 件` が出続けていることを確認した
- [ ] `market-dashboard-latest` に 6 銘柄の項目があり、価格が更新されている
- [ ] 急騰・急落を起こして、`market-dashboard-alerts` に項目が増えた
- [ ] Pub/Sub エディタで `/market/prices` を購読し、イベントが流れてくるのを確認した
- [ ] API キーでの発行がエラーになることを確認した

## 💡 考えてみよう

1. latest テーブルの更新に `PutItem` を使うと、どんな問題が起きるでしょうか？
2. 「アラートが鳴ったら、メールでも知らせたい」とき、どこに何を追加すればよいでしょうか？
3. writer の処理中にエラーが起きて、Lambda が同じバッチを再試行しました。DynamoDB と画面には、それぞれどんな影響がありますか？

<details>
<summary>解答例</summary>

1. 項目がまるごと置き換わるので、tick を書くと `ma`（移動平均）が消え、ma を書くと `price` などが消えてしまいます。
2. 例えば、signals ストリームを読む別の Lambda を追加して、`alert` のあるレコードだけを Amazon SNS に送ります。または、alerts テーブルの **DynamoDB Streams** を有効にして、項目が追加されたら Lambda で SNS に送る方法もあります（09 章）。
3. latest は同じ値で上書きするだけなので、結果は変わりません（**冪等**）。alerts もキーが「時刻 + 記号」なので、同じ項目が上書きされるだけです。一方、画面には同じティックやアラートが **2 回配信** される可能性があります。

</details>

[← 05 Flink で処理](05-flink.md) ｜ [目次](../README.md) ｜ [次へ：07 ダッシュボード →](07-dashboard.md)
