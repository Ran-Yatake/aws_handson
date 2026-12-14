# 07 ダッシュボードで遅延を測ろう

[← 06 保存と配信](06-store-and-deliver.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)

## この章のゴール

- ダッシュボードで、株価・移動平均・アラートが **リアルタイムに流れる** のを確認できる
- AppSync Events の **WebSocket のやり取り** を説明できる
- パイプラインの遅延を **区間ごとに測り**、遅延に効いている設定を説明できる

> [!IMPORTANT]
> この章では、`ticker.py` と Flink のアプリ（`RUNNING`）が動いている必要があります。

---

## 1. ダッシュボードを開く

1. エクスプローラー（Mac は Finder）で `dashboard/index.html` をダブルクリックして、ブラウザで開きます。
2. **接続の設定** の欄に、03 章でメモした **`DashboardConfig`** の値（`{"snapshotUrl": … }` の `{` から `}` まで）を貼り付けて、**接続** をクリックします。
3. 左上の表示が **リアルタイム受信中**（緑の丸）になり、銘柄一覧の価格が動き始めれば成功です。

![ダッシュボードの画面](../images/dashboard-mock.svg)

| 場所 | 表示されるもの | データの出どころ |
|---|---|---|
| 銘柄一覧 | 価格、前回比、移動平均、乖離（価格と移動平均の差） | `/market/prices`（最初だけ snapshot） |
| チャート | 選んだ銘柄の価格（実線）と移動平均（点線） | `/market/prices` |
| アラート | 急騰・急落の履歴（新しい順） | `/market/alerts`（最初だけ snapshot） |
| 遅延の内訳 | 区間ごとの平均の遅延 | ティックに記録された時刻 |

`ticker.py` のターミナルで `HOSHI-` と入力して Enter を押してみましょう。HOSHI の価格が青く光り、アラートの欄に **▼ 急落** が追加されれば、ここまでのパイプラインがすべてつながっています。

> [!TIP]
> 設定はブラウザ（`localStorage`）に保存されるので、次に開いたときは **接続** をクリックするだけで済みます。

> [!WARNING]
> 貼り付けた設定には **API キー** が含まれています。画面のスクリーンショットを共有するときは、接続の設定の欄を閉じておきましょう。

## 2. 開いた瞬間の表示（snapshot）

```js
const res = await fetch(cfg.snapshotUrl);
const data = await res.json();
```

接続をクリックすると、最初に **snapshot Lambda の関数 URL** を呼び、DynamoDB に保存された最新値とアラートを取り出して表示します。AppSync Events は「購読した後に発行されたイベント」しか届けないので、これがないと、開いた直後は表が空っぽになります（とくに、ときどきしか起きないアラートは、しばらく何も表示されません）。

## 3. WebSocket のやり取り

![AppSync Events の WebSocket のやり取り](../images/events-websocket.svg)

`dashboard/index.html` の `connect()` を見てみましょう。ライブラリを使わず、ブラウザに組み込まれている **`WebSocket`** だけで書いています。

### ① 接続（認証情報はサブプロトコルで渡す）

```js
const auth = { host: cfg.httpDns, 'x-api-key': cfg.apiKey };
ws = new WebSocket(`wss://${cfg.realtimeDns}/event/realtime`,
  ['aws-appsync-event-ws', `header-${base64url(JSON.stringify(auth))}`]);
```

ブラウザの WebSocket では、接続のときに自由なヘッダーを付けられません。そこで AppSync Events では、認証情報を JSON → **base64url** にして、**サブプロトコル**（`header-…`）として渡す決まりになっています。`aws-appsync-event-ws` も必ず一緒に指定します。

### ②〜⑤ 初期化と購読

```js
ws.onopen = () => ws.send(JSON.stringify({ type: 'connection_init' }));
...
case 'connection_ack':
  for (const channel of ['/market/prices', '/market/alerts']) {
    const id = crypto.randomUUID();
    ws.send(JSON.stringify({ type: 'subscribe', id, channel, authorization: auth }));
  }
```

`connection_ack` が返ってきたら、2 つのチャネルを購読します。購読ごとに **一意の `id`** を付け、届いたデータがどのチャネルのものかを `id` で見分けます。1 つの WebSocket の接続で、いくつでも購読できます。

### ⑦ データを受け取る

```js
case 'data':
  onEvents(channels[msg.id], msg.event);
```

`event` には、writer が発行した **JSON の文字列** が入っています。`JSON.parse` して、表・チャート・アラートを更新します。

### ⑧ キープアライブと再接続

AppSync Events は、接続が生きている合図として、定期的に **`ka`**（keep alive）を送ってきます。`connection_ack` で知らされた時間（`connectionTimeoutMs`）を過ぎても `ka` が来なければ、接続が切れたとみなして閉じ、**少しずつ間隔を広げながら（+ ばらつきを入れて）再接続** します（指数バックオフ + ジッター）。大勢が同時に切断されたときに、全員が一斉に再接続して負荷が集中するのを防ぐ、定番の書き方です。

> [!NOTE]
> 株価・会社名・アラートの文字列は、すべて **`textContent`** で画面に入れています。`innerHTML` に外から届いた文字列を入れると、悪意のある HTML やスクリプトが実行されるおそれ（**XSS**）があるからです。

## 4. 遅延を区間ごとに測る

![パイプラインの遅延を 4 つの区間に分けて測る](../images/latency-stages.svg)

画面の **遅延の内訳** は、ティックに記録された 5 つの時刻の差から計算しています。

```js
latencies.push({
  gen: t.flink_ms - t.event_ms,         // ① 生成 → Flink で処理
  flink: t.arrival_ms - t.flink_ms,     // ② Flink → signals に到着
  lambda: t.publish_ms - t.arrival_ms,  // ③ 到着 → Lambda が発行
  deliver: receivedMs - t.publish_ms,   // ④ 発行 → ブラウザに到着
  total: receivedMs - t.event_ms,       // 合計
});
```

| 区間 | 主に含まれるもの | 効く設定 |
|---|---|---|
| ① 生成 → Flink で処理 | PC → Kinesis の送信、Flink が Kinesis を読みに行く間隔、Python へのまとめ渡し | `python.fn-execution.bundle.time`（05 章） |
| ② Flink → 到着 | Python から Java への受け渡し、シンクのバッファ | `sink.flush-buffer.timeout`（05 章） |
| ③ 到着 → 発行 | Lambda が Kinesis を読みに行く間隔（1 秒に 1 回程度）、Lambda の起動 | `maxBatchingWindow`（03 章） |
| ④ 発行 → 画面 | AppSync Events の配信、インターネットの通信 | ― |

数値は環境によって変わりますが、合計で **1 秒前後〜数秒** に収まっていれば、うまく動いています。どの区間がいちばん大きいかを見てみましょう。

> [!IMPORTANT]
> **時計のずれに注意。** `event_ms` と受信時刻は **PC の時計**、それ以外は **AWS の時計** です。PC の時計がずれていると、① と ④ がずれます（マイナスになることもあります）。OS の時刻の自動同期を有効にしておきましょう（Windows：**設定** → **時刻と言語** → **日付と時刻** → **今すぐ同期**、Mac：**システム設定** → **一般** → **日付と時刻** → **自動的に設定**）。
>
> なお、**①＋④、②、③、合計** は、PC の時計がずれていても正しい値になります（同じ時計どうしの差になるため）。

## 5. 実験：設定を変えて遅延を比べる

> [!CAUTION]
> `cdk deploy` で Flink のアプリの設定が変わると、**アプリが再起動** します（数分かかります）。この教材ではスナップショットを無効にしているので、再起動すると「前の価格」の状態はリセットされます。

### 実験 A：シンクのバッファを既定に戻す

1. `flink/main.py` の `'sink.flush-buffer.timeout' = '200'` を `'5000'`（既定値の 5 秒）に変えます。
2. `infra` フォルダで `npx cdk deploy` を実行します。
3. Flink のアプリが再び `RUNNING` になったら、ダッシュボードを再読み込みして接続し、**②** の値を比べます。

### 実験 B：Lambda をまとめて呼ぶ

1. `infra/lib/market-dashboard-stack.ts` の ⑦ の `maxBatchingWindow: Duration.seconds(0)` を `Duration.seconds(5)` に変えます。
2. `npx cdk deploy` を実行し、**③** の値と、writer のログの `受信: tick … 件` の件数を比べます。

| 実験 | 予想される変化 | 良いところ |
|---|---|---|
| A：バッファを長く | ② が数秒に増える | Kinesis への書き込み回数が減る |
| B：まとめて呼ぶ | ③ が増え、1 回に届く件数が増える | Lambda の呼び出し回数が減る（料金・負荷が下がる） |

「**まとめるほど効率が良く、安くなるが、遅くなる**」というトレードオフを、数字で確かめられたでしょうか。確認できたら、元の値に戻して `npx cdk deploy` しておきましょう。

---

## ✅ チェックリスト

- [ ] ダッシュボードで、価格と移動平均がリアルタイムに動いた
- [ ] 急騰・急落を起こして、アラートが画面に表示された
- [ ] 遅延の内訳で、いちばん大きい区間を確認した
- [ ] （任意）実験 A または B で、設定による遅延の変化を確認した

## 💡 考えてみよう

1. ダッシュボードを 100 人が同時に開いても、writer Lambda の処理は増えません。なぜでしょうか？
2. 合計の遅延を 100 ミリ秒以下にしたいとき、この構成でまず見直すべき区間はどこでしょうか？
3. ブラウザのタブを長時間開いたままにしておくと、どんな料金がかかるでしょうか？

<details>
<summary>解答例</summary>

1. writer は `/market/prices` に **1 回発行するだけ** で、購読している全員への配信は AppSync Events が引き受けるからです（Pub/Sub の利点）。ただし、AppSync Events の料金は配信の回数（受け取る人の数）に応じて増えます。
2. ③ の「Lambda が Kinesis を読みに行く間隔」です。Lambda のイベントソースは 1 秒に 1 回程度読みに行くので、ここが下限になります。Kinesis の **拡張ファンアウト**（EFO）を使う、Flink から直接 AppSync Events に発行する、などの方法を検討します。
3. AppSync Events の **接続時間** と **配信したメッセージの数** に応じた料金がかかります。使い終わったらタブを閉じましょう。

</details>

[← 06 保存と配信](06-store-and-deliver.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)
