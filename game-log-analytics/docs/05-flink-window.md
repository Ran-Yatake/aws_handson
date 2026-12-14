# 05 Flink でリアルタイム集計しよう

[← 04 プレイログを流す](04-stream-logs.md) ｜ [目次](../README.md) ｜ [次へ：06 Redshift Serverless →](06-redshift.md)

## この章のゴール

- **タンブリングウィンドウ** と **スライディング（ホッピング）ウィンドウ** のちがいを説明できる
- **イベント時刻** と **ウォーターマーク** の役割を説明できる
- Flink アプリを **起動・停止** し、「直近 1 分の死亡多発エリア」をマップで表示できる

> [!CAUTION]
> Flink アプリは **実行中の間ずっと料金がかかります**（KPU × 時間）。この章を始めるときに起動し、**この章の最後で必ず停止** してください。止め忘れると、1 日で数百円〜千円程度、1 か月で数万円になることがあります。

---

## 1. ウィンドウ集計とは

![タンブリングウィンドウとスライディングウィンドウ](../images/window-types.svg)

プレイログは **終わりなく流れ続ける** データです。「死亡数を数える」といっても、いつからいつまでを数えるのかを決めないと、答えが出せません。この「区切り」を **ウィンドウ（窓）** と呼びます。

| 種類 | 区切り方 | 結果が出るタイミング | この教材での使い方 |
|---|---|---|---|
| **タンブリング** | 1 分ごとに区切る。**重ならない** | 1 分に 1 回 | 「10:00〜10:01 に何回？」の記録 |
| **スライディング（ホッピング）** | 幅 1 分の窓を 10 秒ずつずらす。**重なる** | 10 秒に 1 回 | 「**いま** から見て直近 1 分に何回？」のモニター |

> [!NOTE]
> Flink SQL では、スライディングウィンドウを **HOP**（ホッピングウィンドウ）と呼びます。「一定間隔でずらす窓」という意味で、この教材ではどちらの呼び方も同じものを指します。

## 2. イベント時刻とウォーターマーク

![イベント時刻とウォーターマーク](../images/watermark.svg)

スマートフォンのゲームでは、電波が悪いとイベントが **遅れて届く** ことがあります。届いた時刻で数えると、「10:00:59 に倒された」のに「10:01 台の死亡」として数えてしまいます。

そこで Flink では、イベントの中に書かれた **イベント時刻**（ゲームの中で実際に起きた時刻。今回は `ts`）でウィンドウに振り分けます。

では、「10:00〜10:01 の窓」の結果は **いつ出せばいい** でしょうか？ 遅れてくるイベントを永遠に待つわけにはいきません。そこで使うのが **ウォーターマーク** です。

- ウォーターマーク ＝「この時刻より前の出来事は、もう全部届いたはず」という目印
- この教材では「これまでに届いた一番新しいイベント時刻 − **5 秒**」
- ウォーターマークが窓の終わり（10:01:00）を越えたら、その窓を締め切って結果を出す
- 締め切った後に届いたイベントは「遅すぎ」として数えない

待つ時間（5 秒）を長くすると正確になりますが、結果が出るのが遅くなります。**正確さと速さのトレードオフ** です。

## 3. Flink アプリのコードを読もう

![Flink アプリの中身](../images/flink-job.svg)

`flink/main.py` をエディタで開いてみましょう。Python のファイルですが、処理の中身は **Flink SQL** で書いています。

### 3-1. 入力テーブル（Kinesis → テーブル）

```sql
CREATE TABLE game_events (
    event_type STRING,
    player_id  STRING,
    area_id    STRING,
    ts         BIGINT,
    event_time AS TO_TIMESTAMP_LTZ(ts, 3),
    WATERMARK FOR event_time AS event_time - INTERVAL '5' SECOND
) WITH (
    'connector' = 'kinesis',
    'stream.arn' = '…',
    'format' = 'json',
    ...
)
```

- Kinesis のストリームを、**終わりのないテーブル** として扱います。JSON の中から必要な 4 つの項目だけを使います。
- **`event_time AS TO_TIMESTAMP_LTZ(ts, 3)`**：ミリ秒の数値 `ts` から時刻を作る「計算列」です。
- **`WATERMARK FOR …`**：この列をイベント時刻として使い、5 秒まで遅れを待つ、という宣言です。
- `stream.arn` などの値は、03 章で説明した **ランタイムプロパティ** から受け取っています（`load_properties()`）。

### 3-2. 死亡イベントだけのビュー

```sql
CREATE TEMPORARY VIEW deaths AS
SELECT player_id, area_id, event_time
FROM game_events
WHERE event_type = 'death'
```

### 3-3. ウィンドウ集計

```sql
INSERT INTO hot_areas
SELECT 'TUMBLE', DATE_FORMAT(window_start, …), DATE_FORMAT(window_end, …),
       area_id, COUNT(*), COUNT(DISTINCT player_id)
FROM TABLE(
    TUMBLE(TABLE deaths, DESCRIPTOR(event_time), INTERVAL '1' MINUTE)
)
GROUP BY window_start, window_end, area_id
```

- **`TUMBLE(…)`** は「ウィンドウ関数（テーブル値関数）」です。各行に、その行が入る窓の `window_start` と `window_end` を付けます。
- それを `GROUP BY window_start, window_end, area_id` で数えれば、「窓ごと・エリアごとの死亡数」になります。
- スライディングの方は、`TUMBLE` が `HOP(TABLE deaths, DESCRIPTOR(event_time), INTERVAL '10' SECOND, INTERVAL '1' MINUTE)`（10 秒ずらし・幅 1 分）に変わるだけです。
- 2 つの `INSERT` は **ステートメントセット** (`create_statement_set()`) でまとめて、1 つのジョブとして実行します。

> [!TIP]
> 普通の SQL は「いまあるデータを 1 回集計して終わり」ですが、Flink SQL の `INSERT INTO … SELECT` は **止めるまでずっと動き続け**、窓が締め切られるたびに結果を出力します。これを **ストリーミング SQL**（継続的クエリ）と呼びます。

## 4. Flink アプリを起動する

### コンソールで起動する場合

1. コンソールで **Managed Apache Flink** を開き、左のメニューの **アプリケーション** → `game-log-flink` を選びます。
2. **実行 (Run)** をクリックします。スナップショットについて聞かれたら **スナップショットなしで実行** を選び、もう一度 **実行** をクリックします。
3. ステータスが **起動中 (Starting)** → **実行中 (Running)** になるまで、**3〜5 分** ほど待ちます。

### CLI で起動する場合

```bash
aws kinesisanalyticsv2 start-application --application-name game-log-flink
```

状態は次のコマンドで確認できます。`RUNNING` になれば起動完了です。

```bash
aws kinesisanalyticsv2 describe-application --application-name game-log-flink --query "ApplicationDetail.ApplicationStatus" --output text
```

> [!NOTE]
> 起動に失敗して **準備完了 (Ready)** に戻ってしまった場合は、CloudWatch Logs の `/aws/kinesis-analytics/game-log-flink` でエラーを確認します。よくある原因は、JAR ファイルの同梱忘れです（09 章）。

実行中になったら、アプリの画面の **Apache Flink ダッシュボードを開く** をクリックしてみましょう。**Running Jobs** に 1 つのジョブがあり、Source → Calc → Window Aggregate → Sink のような処理のつながり（ジョブグラフ）が見えます。

## 5. プレイログを流して、死亡多発エリアを見る

ターミナルを **2 つ** 開き、どちらも `tools` フォルダで仮想環境を有効にします。

**ターミナル 1**：竜の谷 (D3) で「イベント発生中」にして、プレイログを送ります。

```bash
python game_simulator.py --hotspot D3 --minutes 15
```

**ターミナル 2**：1〜2 分待ってから、集計結果をマップで表示します。

```bash
python watch_hot_areas.py
```

```text
[16:42:10] 死亡数 スライディング（10 秒ごと）  2026-12-08 16:41:00 〜 2026-12-08 16:42:00
       1          2          3          4
  A    0          1 ■        0          0
  B    1 ■        0          2 ■■       0
  C    0          0          1 ■        0
  D    0          2 ■■       6 ■■■■■    0
  ワースト 3: D3 竜の谷（6 回）、D2 黒曜の鉱山（2 回）、B3 古代遺跡（2 回）
```

10 秒ごとに表示が更新され、**竜の谷 (D3)** が目立って多くなっていくはずです。

タンブリングの方も見てみましょう（`Ctrl + C` で止めてから）。

```bash
python watch_hot_areas.py --window tumble
```

こちらは **1 分に 1 回** しか表示が変わりません。スライディングとの更新の速さのちがいを確かめましょう。

> [!TIP]
> DynamoDB のコンソールで **テーブル** → `game-log-hot-areas` → **テーブルアイテムの探索** を開くと、Lambda が保存した集計結果を直接見られます。`window_key` が「ウィンドウの終わり#エリア」になっていることを確認しましょう。

## 6. 実験してみよう

### 実験 1：ホットスポットを変える

ターミナル 1 のシミュレーターを `Ctrl + C` で止め、別のエリアで再開します。

```bash
python game_simulator.py --hotspot B3 --minutes 10
```

1〜2 分後、マップのワーストが **古代遺跡 (B3)** に変わることを確認しましょう。スライディングの方が、タンブリングより **早く変化に気づける** はずです。

### 実験 2：送るのを止めると？

シミュレーターを止めてから、`watch_hot_areas.py` を 1〜2 分見続けてみましょう。**最後の窓の結果が出てこない**（表示が止まる）ことに気づくはずです。なぜでしょうか？（「💡 考えてみよう」で考えます）

### 実験 3：Lambda のログを見る

```bash
aws logs tail /aws/lambda/game-log-hot-area-writer --since 5m
```

`受信: 12 件 / 保存: 12 件` のようなログが、10 秒ごとに出ています。

## 7. Flink アプリを停止する（必ず実施）

確認が終わったら、**すぐに Flink アプリを停止** します。シミュレーターと `watch_hot_areas.py` も `Ctrl + C` で止めておきましょう。

### コンソールで停止する場合

**Managed Apache Flink** → **アプリケーション** → `game-log-flink` → **停止 (Stop)** をクリックします。

### CLI で停止する場合

```bash
aws kinesisanalyticsv2 stop-application --application-name game-log-flink
```

ステータスが **準備完了 (Ready)** に戻れば、Flink の KPU の料金は止まります。

> [!IMPORTANT]
> Flink を止めても、**Firehose → S3 の保存は続きます**（Flink とは別の読み手なので）。06 章以降の分析には影響ありません。

---

## ✅ チェックリスト

- [ ] Flink アプリを起動し、**実行中** になった
- [ ] `watch_hot_areas.py` で、竜の谷 (D3) の死亡が多いことを確認した
- [ ] タンブリングとスライディングの更新のちがいを確認した
- [ ] **Flink アプリを停止し、準備完了 (Ready) に戻ったことを確認した**

## 💡 考えてみよう

1. 実験 2 で、シミュレーターを止めると最後の窓の結果が出てこなかったのはなぜでしょうか？
2. ウォーターマークの待ち時間を 5 秒から 1 分に変えると、`watch_hot_areas.py` の表示はどう変わるでしょうか？
3. 運営チームに「竜の谷で異常に倒されている」と **通知** したい場合、タンブリングとスライディングのどちらの結果を使うと良いでしょうか？ 通知を何度も送りすぎないためには、どんな工夫が必要でしょうか？

<details>
<summary>解答例</summary>

1. 新しいイベントが届かないと、ウォーターマーク（届いた一番新しいイベント時刻 − 5 秒）が進まないからです。窓の終わりをウォーターマークが越えないので、その窓は締め切られず、結果が出ません。本番では、一定時間データが来ないシャードを「アイドル」として扱う設定などで対処します。
2. 窓を締め切るまで 1 分待つようになるので、結果が出るのが約 1 分遅れます。その代わり、1 分以内の遅れで届いたイベントも正しく数えられるようになります。
3. 変化に早く気づけるスライディングが向いています。ただし 10 秒ごとに結果が出るので、そのまま通知すると何度も送ってしまいます。「しきい値を超えた状態が 3 回続いたら通知」「一度通知したら 10 分は送らない」などの工夫が必要です（09 章の発展課題）。

</details>

[← 04 プレイログを流す](04-stream-logs.md) ｜ [目次](../README.md) ｜ [次へ：06 Redshift Serverless →](06-redshift.md)
