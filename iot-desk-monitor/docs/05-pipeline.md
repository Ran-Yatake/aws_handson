# 05 データの流れを確認しよう

[← 04 デバイス接続](04-device.md) ｜ [目次](../README.md) ｜ [次へ：06 アラートとダッシュボード →](06-alert-dashboard.md)

## この章のゴール

- **Kinesis Data Streams** のシャード、パーティションキー、保持期間を説明できる
- **Lambda** が Kinesis のデータをどう受け取り、処理しているかを説明できる
- **DynamoDB** のキー設計と Query の考え方を理解する

シミュレーターは動かしたままにしておいてください。

---

## 1. Kinesis Data Streams のしくみ

![Kinesis Data Streams のしくみ](../images/kinesis-stream.svg)

| 用語 | 説明 |
|---|---|
| **ストリーム** | データの通り道全体（`desk-monitor-stream`） |
| **シャード** | ストリームの中の「レーン」。1 シャードで毎秒 1MB または 1,000 件まで書き込める |
| **レコード** | 流れてくるデータ 1 件。中身（データ本体）とパーティションキー、シーケンス番号を持つ |
| **パーティションキー** | どのシャードに入れるかを決める値。**同じキーのデータは同じシャードに順番どおり入る** |
| **シーケンス番号** | シャード内の通し番号。順番が保証される |
| **保持期間** | データが残る期間（今回は 24 時間）。読んでもすぐには消えない |

今回は、パーティションキーを `deviceId` にしています。そのため、**同じデバイスのデータは必ず送信順に処理** されます。

### 確認：Kinesis にデータが流れているか

**コンソールで確認する方法**

1. **Kinesis → データストリーム → desk-monitor-stream** を開きます。
2. **データビューアー** タブを開き、シャード `shardId-000000000000`、開始位置 **Trim horizon** を選んで **レコードを取得** をクリックします。
3. レコードが表示され、データの中身に `deviceId` と `receivedAt` が追加されていることを確認できます。

**モニタリング** タブの `Incoming records` グラフでも、データが入ってきている様子を確認できます（反映まで数分かかります）。

<details>
<summary>（発展）CLI でレコードを読んでみる</summary>

**Mac / Linux (bash)**

```bash
ITERATOR=$(aws kinesis get-shard-iterator --stream-name desk-monitor-stream \
  --shard-id shardId-000000000000 --shard-iterator-type TRIM_HORIZON \
  --query ShardIterator --output text)
aws kinesis get-records --shard-iterator "$ITERATOR" --limit 3
```

**Windows (PowerShell)**

```powershell
$it = aws kinesis get-shard-iterator --stream-name desk-monitor-stream `
  --shard-id shardId-000000000000 --shard-iterator-type TRIM_HORIZON `
  --query ShardIterator --output text
aws kinesis get-records --shard-iterator $it --limit 3
```

`Data` の値は **base64** でエンコードされています。base64 デコードのツールで元に戻すと、JSON が現れます。

</details>

## 2. Lambda (processor) のしくみ

![Lambda (processor) の処理](../images/lambda-processor.svg)

Lambda は Kinesis から、次のような **イベント** を受け取ります（一部省略）。

```json
{
  "Records": [
    {
      "kinesis": {
        "partitionKey": "desk-01",
        "sequenceNumber": "49650...",
        "data": "eyJ0ZW1wZXJhdHVyZSI6IDI0LjMsICJodW1pZGl0eSI6IDQ1LjEsIC4uLn0="
      },
      "eventSource": "aws:kinesis"
    }
  ]
}
```

`lambda/processor/index.py` を開いて、処理の流れを追いかけてみましょう。

```python
payload = base64.b64decode(record["kinesis"]["data"])  # 1. base64 をデコード
message = json.loads(payload)                          # 2. JSON に変換
item = to_item(message)                                # 3. DynamoDB の項目を作る
batch.put_item(Item=item)                              #    まとめて書き込む
```

- **`batch_writer()`** を使うと、複数件の書き込みを自動でまとめて送ってくれます。
- DynamoDB は Python の `float` をそのまま保存できないため、`Decimal` に変換しています。
- 処理中にエラーが起きると、**バッチ全体が再試行** されます（最大 3 回）。

### 確認：Lambda のログを見る

ターミナルで次のコマンドを実行すると、ログがリアルタイムで流れてきます（`Ctrl + C` で終了）。

```bash
aws logs tail /aws/lambda/desk-monitor-processor --follow
```

```text
2026-12-07T05:02:31 START RequestId: ...
2026-12-07T05:02:31 受信したレコード数: 1
2026-12-07T05:02:31 END RequestId: ...
```

> [!TIP]
> `受信したレコード数` が 1 や 2 なのは、データが 10 秒に 1 件しか来ないためです。デバイスが何百台もあれば、1 回の呼び出しで 100 件まとめて処理できます。

## 3. DynamoDB のキー設計

![DynamoDB のテーブル設計](../images/dynamodb-table.svg)

DynamoDB では、**データをどう取り出したいか** から逆算してキーを決めます。

今回やりたいのは「**あるデバイスの、直近 N 分のデータを時刻順に取り出す**」ことです。そこで次のようにしました。

| キー | 属性 | 理由 |
|---|---|---|
| パーティションキー | `deviceId` | デバイスごとにデータをまとめる |
| ソートキー | `ts` | 同じデバイス内で時刻順に並ぶので、範囲指定で取り出せる |

この設計なら、次のような **Query** で必要なデータだけを効率よく読めます。

```text
deviceId = "desk-01" AND ts >= (今 - 60 分)
```

> [!NOTE]
> テーブル全体を読む **Scan** は、データが増えるほど遅く、高くなります。DynamoDB では、**Query で取り出せるようにキーを設計する** のが基本です。

`desk-01#alert` という特別な項目は、CO2 アラートの状態を覚えておくためのものです（06 章で説明します）。

### 確認：DynamoDB にデータが入っているか

1. **DynamoDB → 項目を探索 → DeskMonitorReadings** を開きます。
2. **クエリ** を選び、パーティションキー `deviceId` に `desk-01` を入力して **実行** します。
3. 10 秒ごとのデータが、`ts` の順に並んでいることを確認します。

ソートキーの条件に「次より大きい」と最近の時刻（ミリ秒）を入れると、範囲で絞り込めます。

---

## ✅ チェックリスト

- [ ] Kinesis のデータビューアーでレコードを確認した
- [ ] `aws logs tail` で Lambda のログを確認した
- [ ] DynamoDB のクエリで `desk-01` のデータを確認した

## 💡 考えてみよう

1. パーティションキーをランダムな値にすると、何が困るでしょうか？（ヒント：処理の順番）
2. デバイスが 1 万台に増え、1 台あたり 1 秒に 1 件送るようになったら、シャードはいくつ必要でしょうか？（1 件 = 約 100 バイトとします）
3. 「全デバイスの最新値を一覧表示したい」場合、今のキー設計で効率よく取り出せるでしょうか？

<details>
<summary>ヒント・解答例</summary>

1. 同じデバイスのデータが別々のシャードに入るため、処理の順番が保証されなくなります（古いデータで新しいデータを上書きしてしまう、など）。
2. 毎秒 10,000 件、約 1MB/秒なので、件数の上限（1 シャード 1,000 件/秒）から **少なくとも 10 シャード** が必要です。余裕をみて、それ以上にします。オンデマンドモードにすれば自動で調整されます。
3. デバイスごとに Query が必要で、効率は良くありません。「最新値だけを持つ別テーブル」や「グローバルセカンダリインデックス (GSI)」を検討します。

</details>

[← 04 デバイス接続](04-device.md) ｜ [目次](../README.md) ｜ [次へ：06 アラートとダッシュボード →](06-alert-dashboard.md)
