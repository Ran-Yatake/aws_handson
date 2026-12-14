# 09 発展課題とトラブルシューティング

[← 08 後片付け](08-cleanup.md) ｜ [目次](../README.md)

## この章のゴール

- 発展課題で、ストリーム処理やリアルタイム配信を **自分で拡張** できる
- うまく動かないときに、**データの流れの上流から順番に** 原因を探せる

---

## 発展課題

難しさの目安：★ かんたん ／ ★★ ふつう ／ ★★★ チャレンジ

> [!CAUTION]
> 発展課題に取り組むときも、Flink のアプリは **使うときだけ起動** し、終わったら 08 章の後片付けを必ず実施してください。

### ★ しきい値とウィンドウを変える

`infra/cdk.json` の値を変えて、もう一度デプロイしてみましょう。

```json
"context": {
  "spikeThresholdPct": 2,
  "maWindowSeconds": 60,
  "maSlideSeconds": 5
}
```

```bash
cd infra
npx cdk deploy
```

しきい値を下げるとアラートが増え、ウィンドウを広げると移動平均の線がなめらかになります（そのぶん、価格の動きへの追従は遅くなります）。`maWindowSeconds` は `maSlideSeconds` の整数倍にしてください。

### ★ 銘柄を増やす

`tools/ticker.py` の `SYMBOLS` に、**架空の** 銘柄を追加してみましょう。Flink・Lambda・ダッシュボードは、銘柄の数を決め打ちしていないので、そのまま表示されるはずです。

### ★★ 移動平均からの乖離でアラートを出す

今は「1 つ前の価格」と比べていますが、「移動平均から 5% 以上離れたら」アラートを出す方法も考えてみましょう。

- ヒント 1：Flink SQL で、`tick_signals` と移動平均の結果を **銘柄と時刻で結合（JOIN）** する方法があります。
- ヒント 2：もっと簡単に、`SpikeDetector` の状態に「直近 N 件の価格のリスト」（`ListState`）を持たせ、その平均と比べる方法もあります。

### ★★ 出来高の急増を検知する

ティックには `volume`（出来高）も入っています。「直近 1 分の出来高の合計が、その前の 1 分の 3 倍を超えたら」アラートを出してみましょう。

- ヒント：`TUMBLE`（1 分ごとの固定の窓）で出来高を合計し、その結果を `key_by` して、前の窓の合計を **状態** に覚えておきます。
- `ticker.py` にも、ときどき出来高を急に増やすイベントを追加しましょう。

### ★★ ローソク足（4 本値）を作る

1 分ごとの **始値・高値・安値・終値**（OHLC）を出して、ダッシュボードにローソク足のチャートを描いてみましょう。

```sql
SELECT symbol, window_start,
       FIRST_VALUE(price) AS open_price, MAX(price) AS high_price,
       MIN(price) AS low_price, LAST_VALUE(price) AS close_price
FROM TABLE(TUMBLE(TABLE tick_signals, DESCRIPTOR(event_time), INTERVAL '1' MINUTE))
GROUP BY symbol, window_start, window_end
```

チャートは、Chart.js のプラグイン（chartjs-chart-financial）などで描けます。

### ★★ アラートをメールで知らせる

1. **Amazon SNS** のトピックを作り、自分のメールアドレスをサブスクライブします。
2. `market-dashboard-alerts` テーブルの **DynamoDB Streams** を有効にし、項目が追加されたら Lambda を呼び出して、SNS に通知します。

> [!NOTE]
> 急変は 1 分に 1〜2 回起きるので、そのままではメールが大量に届きます。「同じ銘柄は 10 分に 1 回まで」のように、**通知の間引き** も考えましょう。

### ★★ AppSync Events のイベントハンドラーで絞り込む

今は `/market/prices` に全銘柄をまとめて流しています。チャネル名前空間に **イベントハンドラー**（`onPublish` / `onSubscribe`）を付けて、「`/market/prices/MOCHI` を購読した人には MOCHI だけを届ける」ようにしてみましょう。CDK では `addChannelNamespace` の `code` に JavaScript のコードを渡します。

### ★★★ 購読を Cognito で認証する

API キーをやめて、**Amazon Cognito のユーザープール** にログインした人だけが購読できるようにしてみましょう。Event API の認証に `USER_POOL` を追加し、名前空間の `subscribeAuthModeTypes` を変えます。ブラウザでは、ログインで受け取った ID トークンを、`x-api-key` の代わりに `Authorization` として渡します。

### ★★★ Flink 2.x に移行する

2026 年 12 月時点で、Managed Service for Apache Flink は Flink 2.2 / 2.3 に対応しています。次の点を変えて、Flink 2.2 で動かしてみましょう。

| 変えるところ | 1.20（今） | 2.2 |
|---|---|---|
| `runtimeEnvironment` | `FLINK-1_20` | `FLINK-2_2` |
| コネクタ | `flink-sql-connector-aws-kinesis-streams` 5.1.0-1.20 | 同じ名前の 6.x（2.0 用） |
| Python | 3.11 | 3.12 |

- Flink 2.x には **破壊的変更** があります。AWS の「Amazon Managed Service for Apache Flink 2.2」のページで、変更点を確認してから取り組みましょう。
- `download_connector.py` の版と SHA-1、`bin/app.ts` と `market-dashboard-stack.ts` の JAR のファイル名も変える必要があります。

### ★★★ 構成を発展させる

| アイデア | 使うサービス |
|---|---|
| Lambda を通さず、Flink から直接 DynamoDB に書く | Flink の **DynamoDB コネクタ** |
| ティックを長期間保存して、SQL で分析する | **Amazon Data Firehose** → **S3** → **Athena** |
| 銘柄が増えてもシャードの数を気にしない | Kinesis の **オンデマンドモード** |
| 生成側を PC ではなく AWS 上で動かす | **ECS (Fargate)** や **Lambda** + EventBridge Scheduler |
| ダッシュボードを Web に公開する | **S3** + **CloudFront** + **Cognito** |

---

## トラブルシューティング

> [!TIP]
> 困ったときは、**データの流れの上流から順番に** 確認しましょう。
> ticker.py → Kinesis (ticks) → Flink → Kinesis (signals) → writer Lambda → DynamoDB / AppSync Events → ダッシュボード

### デプロイ

| 症状 | 原因と対処 |
|---|---|
| `Flink のコネクタが見つかりません` | 02 章の手順 8（`python download_connector.py`）を実行します。`cdk destroy` のときは `-c skipJarCheck=true` を付けても実行できます |
| `download_connector.py` が `SHA-1 が一致しません` で止まる | ダウンロードが途中で切れた可能性があります。もう一度実行します。何度やっても失敗する場合は、講師に相談してください |
| `cdk deploy` が Flink のアプリのところで失敗する | CloudFormation の **イベント** タブでエラーを確認します。IAM ロールの権限がまだ反映されていないことが原因の場合は、少し待ってからもう一度デプロイします |
| 2 回目の `cdk deploy` で、Flink のアプリやロギングの設定の更新に失敗する | Flink のアプリが `STARTING` などの途中の状態のときは更新できません。`RUNNING` か `READY` になるまで待ってから、もう一度デプロイします |

### Flink のアプリが起動しない・すぐ止まる

ログを確認します（エラーだけを表示）。

```bash
aws logs tail /aws/kinesis-analytics/market-dashboard-flink --since 30m --filter-pattern ERROR
```

| ログのメッセージ（一部） | 原因と対処 |
|---|---|
| `Could not find any factory for identifier 'kinesis'` | コネクタの JAR が zip に入っていないか、`jarfile` のパスが違います。`flink/lib/` に JAR があることを確認して、`cdk deploy` し直します |
| `プロパティグループ MarketConfig が見つかりません` | アプリの設定（ランタイムプロパティ）が変わっています。`cdk deploy` し直します |
| `AccessDeniedException`（kinesis） | Flink のロールの権限が足りません。`market-dashboard-stack.ts` の ⑤ を変更していないか確認します |
| `ResourceNotFoundException`（kinesis） | ストリームの ARN が違います。`MarketConfig` の `TicksStreamArn` などを確認します |
| Python の `SyntaxError` や `NameError` | `main.py` を書き換えたときの間違いです。行番号を見て直し、`cdk deploy` し直します |

> [!NOTE]
> アプリの画面で、状態が `RUNNING` なのに **Apache Flink ダッシュボード** でジョブが `RESTARTING` を繰り返している場合も、上のログでエラーを確認します。

> [!TIP]
> 起動のときに「スナップショット」に関するエラーが出た場合は、コンソールの **実行** で **スナップショットなしで実行** を選んで起動してください。

### データが流れない

| 確認する場所 | 確認方法 | よくある原因 |
|---|---|---|
| ① ticker.py | ターミナルに `送信 … 件` が出続けているか | 60 分たって自動停止した／認証の期限切れ（`ExpiredToken`） |
| ② Kinesis (ticks) | データビューアー（04 章） | ①の失敗 |
| ③ Flink | アプリの状態が `RUNNING` か、Flink ダッシュボードのレコード数 | アプリが止まっている（READY）／起動に失敗している（上の表） |
| ④ Kinesis (signals) | データビューアー（05 章） | ③の失敗 |
| ⑤ writer Lambda | `aws logs tail /aws/lambda/market-dashboard-writer --since 5m` | 下の表 |
| ⑥ DynamoDB | 項目を探索（06 章） | ⑤の失敗 |
| ⑦ ダッシュボード | 左上の接続の状態 | 下の表 |

> [!NOTE]
> 移動平均（`kind = "ma"`）だけが出ない場合は、**ウォーターマーク** が進んでいない可能性があります。ティックが流れ続けていないと、ウィンドウは閉じません（05 章）。`ticker.py` が動いていることを確認してください。

### writer Lambda のエラー

| ログのメッセージ | 原因と対処 |
|---|---|
| `AppSync Events への発行に失敗しました: HTTP Error 401` / `403` | 発行の権限（`grantPublish`）か、名前空間の発行の認証（IAM）の設定が変わっています。`market-dashboard-stack.ts` の ③ と ⑦ を確認します |
| `AccessDeniedException`（dynamodb） | テーブルへの書き込み権限がありません。⑦ の `grantWriteData` を確認します |
| `Task timed out` | AppSync Events や DynamoDB への通信に時間がかかっています。しばらくして直らなければ、タイムアウトを延ばします |

### ダッシュボード

| 症状 | 原因と対処 |
|---|---|
| `設定の形式が正しくありません` | `DashboardConfig` の `{` から `}` まで、すべてを貼り付けたか確認します |
| `初期データの読み込みに失敗しました: Failed to fetch` | `snapshotUrl` が間違っているか、スタックが削除されています。03 章の Outputs を確認します |
| `エラー（subscribe_error）: … Unauthorized …` | API キーの有効期限（7 日）が切れている可能性があります。`npx cdk deploy` し直すと新しい期限が設定されます。API キーの値が変わった場合は、新しい `DashboardConfig` を貼り付けます |
| `切断されました。… 秒後に再接続します…` を繰り返す | `realtimeDns` が間違っているか、学校のネットワークで WebSocket（`wss://`）が遮断されている可能性があります。別のネットワークで試すか、講師に相談します |
| 接続できたのに何も動かない | 上流（ticker.py・Flink）が止まっていないか、「データが流れない」の表を上から確認します |
| 遅延の ① や ④ がマイナスになる | PC の時計がずれています。OS の時刻の自動同期を有効にします（07 章） |
| 同じアラートが 2 回表示される | writer Lambda が再試行されると、同じイベントが 2 回配信されることがあります（06 章の 💡） |

---

## おつかれさまでした 🎉

この教材では、**データを流す → ストリームで処理する（状態・ウィンドウ）→ 保存する → リアルタイムに配信する → 遅延を測る** という、低遅延のデータパイプラインの一連の流れを体験しました。この流れは、株価だけでなく、IoT のセンサーの監視、ゲームのランキング、配送の追跡、不正利用の検知など、「今起きていること」にすぐ反応したい、さまざまな場面で使われています。

> [!CAUTION]
> まだの場合は、必ず [08 後片付け](08-cleanup.md) を実施してください。

[← 08 後片付け](08-cleanup.md) ｜ [目次](../README.md)
