# 05 Flink でストリーム処理しよう

[← 04 データを流す](04-ticker.md) ｜ [目次](../README.md) ｜ [次へ：06 保存と配信 →](06-store-and-deliver.md)

## この章のゴール

- Flink の **キー付き状態** を使って、「前の価格」と比べる処理を説明できる
- **イベント時刻・ウォーターマーク・スライディングウィンドウ** を説明できる
- Flink のアプリを **起動・確認・停止** できる

> [!CAUTION]
> この章で Flink のアプリを **起動すると、KPU の時間課金が始まります**。データが流れていなくても課金されます。章の最後の「7. アプリを止める」まで、必ず進めてください。

---

## 1. Flink の用語

| 用語 | 意味 |
|---|---|
| **ジョブ** | Flink で動かす処理のまとまり。この教材では `main.py` が 1 つのジョブを作る |
| **ソース / シンク** | データの入口 / 出口。今回はどちらも Kinesis |
| **オペレーター** | ジョブの中の 1 つ 1 つの処理（振り分け、急変の検知、集計など） |
| **並列度 (parallelism)** | 同じ処理を何個並べて動かすか。今回は 1 |
| **KPU** | Managed Service for Apache Flink の処理能力の単位（1 KPU ＝ 1 vCPU・4 GB メモリ）。料金も KPU 単位 |
| **状態 (state)** | Flink が覚えておく値。障害が起きても失われないように、自動で保存される |

## 2. ジョブの全体像

![Flink ジョブの中身](../images/flink-job-graph.svg)

`flink/main.py` を開いてみましょう。この教材の Flink のアプリは **PyFlink**（Python 版の Flink）で書いていて、2 つの書き方を組み合わせています。

- **Flink SQL（Table API）**：Kinesis との接続と、ウィンドウでの集計。SQL なので短く書けます。
- **DataStream API**：「前の価格を覚えておいて比べる」処理。1 件ずつ Python のコードで処理し、**状態** を直接使えます。

番号は図の番号に対応しています。

## 3. ① 入力を「表」として定義する

```python
t_env.execute_sql(f"""
    CREATE TABLE ticks (
        symbol   STRING,
        name     STRING,
        price    DOUBLE,
        volume   INT,
        event_ms BIGINT
    ) WITH (
        'connector' = 'kinesis',
        'stream.arn' = '{props["TicksStreamArn"]}',
        'aws.region' = '{region}',
        'source.init.position' = 'LATEST',
        'format' = 'json',
        'json.ignore-parse-errors' = 'true'
    )
""")
```

Flink SQL では、Kinesis のストリームを **表（テーブル）** のように扱えます。ただし、ふつうのデータベースの表と違い、行が **終わりなく増え続ける表** です。

| オプション | 意味 |
|---|---|
| `'connector' = 'kinesis'` | 02 章でダウンロードしたコネクタを使う |
| `'stream.arn'` | 読み込むストリーム（03 章の `MarketConfig` から受け取る） |
| `'source.init.position' = 'LATEST'` | 起動した後に届いたデータから読む（`TRIM_HORIZON` にすると、残っている一番古いデータから） |
| `'format' = 'json'` | 1 件を JSON として読み、列に分ける |
| `'json.ignore-parse-errors' = 'true'` | 壊れた JSON が来ても止まらずに読み飛ばす |

`props` は、`load_properties()` が `/etc/flink/application_properties.json` から読んだ設定です。Managed Service for Apache Flink は、03 章の **プロパティグループ** を、このファイルに置いてくれます。

## 4. ② キー付き状態で急騰・急落を見つける

![キー付き状態](../images/keyed-state.svg)

```python
ticks = t_env.to_data_stream(t_env.sql_query("SELECT symbol, name, price, event_ms FROM ticks"))
tick_signals = (
    ticks
    .key_by(lambda t: t[0], key_type=Types.STRING())  # 銘柄 (symbol) ごとに分ける
    .process(SpikeDetector(threshold_pct), output_type=TICK_SIGNAL_TYPE)
)
```

- `to_data_stream` で、表を **DataStream**（1 件ずつ流れるデータ）に変えます。
- **`key_by`** で、銘柄の記号ごとにデータを振り分けます。
- 振り分けた先で、`SpikeDetector` が 1 件ずつ処理します。

```python
class SpikeDetector(KeyedProcessFunction):
    def open(self, runtime_context: RuntimeContext):
        self.prev_price = runtime_context.get_state(ValueStateDescriptor("prev_price", Types.DOUBLE()))

    def process_element(self, tick, ctx):
        symbol, name, price, event_ms = tick[0], tick[1], tick[2], tick[3]

        prev = self.prev_price.value()  # この銘柄の 1 つ前の価格（最初は None）
        self.prev_price.update(price)   # 次のティックのために今の価格を覚える
        ...
        change_pct = (price - prev) / prev * 100
        if change_pct >= self.threshold_pct:
            alert = "SPIKE_UP"
        elif change_pct <= -self.threshold_pct:
            alert = "SPIKE_DOWN"
```

ポイントは **`ValueState`（値の状態）** です。

- `self.prev_price` は 1 つの変数に見えますが、実際には **キー（銘柄）ごとに別々の値** が入っています。MOCHI のティックを処理しているときは MOCHI の値、NEKO のときは NEKO の値が読み書きされます。同じコードのまま、銘柄がいくつ増えても動きます。
- 状態は、Flink の **チェックポイント** で定期的に（既定で 1 分ごと）自動保存されます。アプリが障害で再起動しても、保存した状態と、Kinesis のどこまで読んだか（読み取り位置）から再開できます。

> [!TIP]
> もし `prev_price` を Python のふつうの変数（例：`dict`）に入れると、並列度を増やしたときに銘柄ごとの振り分けとずれたり、再起動で消えたりします。「覚えておく値は状態に入れる」のが Flink の基本です。

`flink_ms` には、**Flink がこのティックを処理した時刻** を入れています。07 章の遅延の計測で使います。

## 5. イベント時刻とウォーターマーク

```python
t_env.create_temporary_view(
    "tick_signals",
    t_env.from_data_stream(
        tick_signals,
        Schema.new_builder()
        .column_by_expression("event_time", "TO_TIMESTAMP_LTZ(event_ms, 3)")
        .watermark("event_time", "event_time - INTERVAL '1' SECOND")
        .build(),
    ),
)
```

DataStream を、もう一度 **表** に戻しています。このとき、2 つの大事な設定をしています。

- **イベント時刻**：`event_ms`（ミリ秒の数値）を時刻に変えて、`event_time` 列にします。Flink は「データが **届いた** 時刻」ではなく、「データが **起きた** 時刻」でウィンドウを区切ります。ネットワークの遅れがあっても、正しい 20 秒間で集計できます。
- **ウォーターマーク**：「届いた中で一番新しいイベント時刻 − 1 秒」を、「**この時刻までのデータは出そろった**」とみなす目印です。1 秒までの遅れは待ってから集計します。

## 6. ③④ 出力と、スライディングウィンドウの移動平均

### ③ 急変の判定つきのティックを、そのまま出力

```python
statements.add_insert_sql("""
    INSERT INTO signals_tick
    SELECT 'tick', symbol, name, price, prev_price, change_pct, alert, event_ms, flink_ms
    FROM tick_signals
""")
```

`signals_tick` は、`signals` ストリームに書き出す表です（`CREATE TABLE signals_tick … WITH ('connector' = 'kinesis', …)`）。

### ④ 移動平均（HOP ウィンドウ）

![スライディング（HOP）ウィンドウ](../images/sliding-window.svg)

```sql
INSERT INTO signals_ma
SELECT 'ma', symbol, ROUND(AVG(price), 2), MIN(price), MAX(price), COUNT(*), MAX(event_ms),
       DATE_FORMAT(window_end, 'HH:mm:ss')
FROM TABLE(
    HOP(TABLE tick_signals, DESCRIPTOR(event_time), INTERVAL '2' SECOND, INTERVAL '20' SECOND))
GROUP BY symbol, window_start, window_end
```

- **`HOP`（ホップ）ウィンドウ** は、Flink での **スライディングウィンドウ** の名前です。「幅 20 秒」の窓を「2 秒ずつ」ずらしながら、その中の平均を出します。これが **移動平均** です。
- `GROUP BY symbol, window_start, window_end` で、**銘柄ごと・窓ごと** に 1 行の結果になります。
- 窓の結果は、**ウォーターマークが窓の終わりを過ぎたとき** に確定して出力されます。
- 幅（20 秒）は、ずらす間隔（2 秒）の **整数倍** にします。値は `cdk.json` の `maWindowSeconds` と `maSlideSeconds` で変えられます。

| ウィンドウの種類 | Flink での名前 | 特徴 |
|---|---|---|
| タンブリング | `TUMBLE` | 重ならない固定の窓（例：1 分ごとの集計） |
| スライディング | `HOP` | 重なりながらずれていく窓（例：移動平均） |
| セッション | `SESSION` | データが途切れるまでを 1 つの窓にする（例：1 回のログイン中の操作） |

### 1 つのジョブにまとめて実行する

```python
statements.attach_as_datastream()
env.execute("market-dashboard")
```

SQL の `INSERT` 2 つと、DataStream の処理を、**1 つのジョブにまとめて** 実行します。こうすると、Kinesis のソース（`ticks` を読む部分）が 1 つで済みます。

### 遅延を小さくするための設定

| 設定 | 場所 | 意味 |
|---|---|---|
| `'sink.flush-buffer.timeout' = '200'` | 出力の表の `WITH` | Kinesis に書き出す前にためる時間（ミリ秒）。既定は 5 秒で、そのままだと最大 5 秒遅れる |
| `python.fn-execution.bundle.time = 100` | `Configuration` | Java と Python の間でデータをまとめて受け渡す時間（ミリ秒）。既定は 1 秒 |

どちらも「まとめて送るほど効率は良いが、遅れる」という **スループットと遅延のトレードオフ** です。07 章で実際に測ります。

## 7. アプリを起動する

`ticker.py` が動いていることを確認してから（止まっていたら 04 章の手順 3 で起動）、Flink のアプリを起動します。

### コンソールで起動する場合

1. コンソールで **Managed Apache Flink** → **アプリケーション** → `market-dashboard-flink` を開きます。
2. **実行 (Run)** をクリックします。スナップショットの選択が表示された場合は、**スナップショットなしで実行** を選びます。

### CLI で起動する場合

```bash
aws kinesisanalyticsv2 start-application --application-name market-dashboard-flink
```

状態は次のコマンドで確認できます。

```bash
aws kinesisanalyticsv2 describe-application --application-name market-dashboard-flink --query "ApplicationDetail.ApplicationStatus" --output text
```

`STARTING` → `RUNNING` に変わるまで、**数分** かかります。

![Flink のアプリの状態](../images/flink-deploy.svg)

> [!WARNING]
> **`RUNNING` になった時点から、KPU の時間課金が始まります。** この教材の設定（1 KPU）でも、アプリの管理用にもう 1 KPU 分が加わります。休憩するとき・授業が終わるときは、必ず「9. アプリを止める」を実行してください。

## 8. 動いていることを確認する

### Apache Flink ダッシュボード

アプリの画面の **Apache Flink ダッシュボードを開く** をクリックすると、Flink 本来の管理画面が開きます。**Running Jobs** → `market-dashboard` を開くと、図のようなオペレーターのつながり（ジョブグラフ）と、それぞれが処理したレコード数が見られます。

### 出力（signals）を見る

Kinesis → `market-dashboard-signals` → **データビューアー** で、レコードを取得してみましょう（04 章と同じ手順）。2 種類のレコードが見えるはずです。

```json
{"kind":"tick","symbol":"MOCHI","name":"もちもち製菓","price":1203.4,"prev_price":1202.9,"change_pct":0.042,"alert":"","event_ms":1796700000000,"flink_ms":1796700000180}
```

```json
{"kind":"ma","symbol":"MOCHI","ma":1201.87,"min_price":1199.0,"max_price":1203.4,"ticks":40,"last_event_ms":1796700000000,"window_end":"12:00:02"}
```

### 急騰を起こしてみる

`ticker.py` のターミナルで `MOCHI` と入力して Enter を押し、すぐに signals のレコードを取得してみましょう。`"alert":"SPIKE_UP"` と、3 以上の `change_pct` が入ったレコードが見つかれば成功です。

### ログを見る

```bash
aws logs tail /aws/kinesis-analytics/market-dashboard-flink --since 10m
```

Flink のログは量が多いので、エラーを探すときは `--filter-pattern ERROR` を付けると便利です。起動に失敗する場合は、09 章のトラブルシューティングを見てください。

> [!NOTE]
> **Studio ノートブックについて**：Managed Service for Apache Flink には、ブラウザで SQL や Python を対話的に試せる **Studio ノートブック**（Apache Zeppelin）もあります。ただし Studio のランタイムは Flink 1.15 のままで、Flink 2.2 以降では Studio に対応していません。この教材では、本番と同じ「S3 に置いたアプリを実行する」形を学ぶため、Studio は使いません。

## 9. アプリを止める（課金を止める）

06・07 章も続けて進める場合は、**動かしたままで** 次の章へ進んでかまいません。今日はここまでにする場合や、休憩する場合は止めましょう。

コンソールの場合はアプリの画面で **停止 (Stop)** をクリックします。CLI の場合は次のとおりです。

```bash
aws kinesisanalyticsv2 stop-application --application-name market-dashboard-flink
```

状態が `STOPPING` → `READY` になれば、KPU の課金は止まります。もう一度使うときは、手順 7 で起動します。

> [!IMPORTANT]
> Flink を止めても、**Kinesis のシャードの課金は続きます**。その日の実習が終わったら、08 章の `cdk destroy` まで必ず実施してください。

---

## ✅ チェックリスト

- [ ] `SpikeDetector` の `prev_price` が「銘柄ごとに別の値」になる理由を説明できる
- [ ] HOP ウィンドウの「幅」と「ずらす間隔」を説明できる
- [ ] Flink のアプリを起動し、`RUNNING` になった
- [ ] signals に `kind` が `tick` と `ma` の 2 種類のレコードが出ていることを確認した
- [ ] `MOCHI` を急騰させて、`SPIKE_UP` のレコードを見つけた

## 💡 考えてみよう

1. ウォーターマークを「イベント時刻 − 1 秒」から「− 10 秒」に変えると、移動平均の結果にどんな影響があるでしょうか？
2. 「前の価格」ではなく「直近 20 秒の移動平均」と比べて急変を判定するように変えると、どんな違いが出るでしょうか？
3. 銘柄が 1 万に増えて、並列度を 4 にしました。`SpikeDetector` のコードは変える必要があるでしょうか？

<details>
<summary>解答例</summary>

1. 10 秒遅れて届いたデータまで待ってから集計するので、取りこぼしは減りますが、移動平均が画面に出るまでが約 9 秒遅くなります。**正確さと速さのトレードオフ** です。
2. 「前の価格」との比較は 1 回の大きな動きに敏感です。移動平均と比べると、少しずつ上がり続けて平均から離れていく動き（じわじわ上昇）も検知できますが、急変が平均に取り込まれるまでアラートが続きやすくなります（09 章の発展課題）。
3. 変える必要はありません。`key_by` によって、同じ銘柄は必ず同じ並列の担当に振り分けられ、状態もキーごとに分かれているからです。

</details>

[← 04 データを流す](04-ticker.md) ｜ [目次](../README.md) ｜ [次へ：06 保存と配信 →](06-store-and-deliver.md)
