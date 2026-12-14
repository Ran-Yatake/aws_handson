# 09 発展課題とトラブルシューティング

[← 08 後片付け](08-cleanup.md) ｜ [目次](../README.md)

## この章のゴール

- 教材の内容を **自分で発展させる** アイデアを知る
- うまく動かないときに、**どこを見ればよいか** が分かる

---

## 1. 発展課題

難しさを ★ で表しています。どれも、08 章で後片付けをする **前に** 取り組み、終わったら必ず `cdk destroy` してください。

| 難しさ | 課題 | ヒント |
|---|---|---|
| ★ | Firehose の出力を **GZIP 圧縮** する | `compression: firehose.Compression.GZIP` を指定します。Redshift の `COPY` に `GZIP` を追加し、Glue テーブルはそのままで読めるか試してみましょう |
| ★ | 死亡ホットスポットが一定数を超えたら **メールで通知** する | Lambda `game-log-hot-area-writer` で `deaths` が閾値を超えたら SNS に発行します。CloudWatch のカスタムメトリクスとアラームでも作れます |
| ★ | パーティションの追加を **Glue クローラー** で自動化する | `tools/add_partitions.py` の代わりにクローラーを作り、スケジュールで実行します。クローラーが作るテーブル定義と、CDK で作った定義の違いも比べてみましょう |
| ★★ | Firehose で **Parquet に変換** して保存する | Firehose の `dataFormatConversion`（レコード形式の変換）で、Glue テーブル `raw_events` のスキーマを使って Parquet に変換します。CSV/JSON と比べて、Spectrum のスキャン量（`sys_external_query_detail`）がどれだけ減るか確かめましょう |
| ★★ | Flink で **プレイヤーごとのセッション** を集計する | Flink SQL の `SESSION` ウィンドウ（ウィンドウ TVF）を使い、ログインからログアウトまでの長さを集計します |
| ★★ | 集計結果を **マテリアライズドビュー** にする | 07 章のクエリ（日別 DAU やエリア別の死亡数）を `CREATE MATERIALIZED VIEW` にし、`AUTO REFRESH YES` を試します |
| ★★ | クエリを **スケジュール実行** する | クエリエディタ v2 のスケジュール機能で、毎朝 `04_build_star.sql` を実行するようにします（必要な IAM ロールも調べてみましょう） |
| ★★★ | Flink アプリを **Flink 2.x** に上げる | ランタイムを新しいバージョンにし、対応する Kinesis コネクタに差し替えます。リリースノートで、変わった設定や API を調べるのがポイントです |
| ★★★ | 分析結果を **Quick Sight のダッシュボード** にして公開する | 07 章の分析をダッシュボードとして公開し、日別の自動更新（SPICE の更新スケジュール）を設定します。**料金に注意** し、終わったら解約します |

> [!TIP]
> Parquet 変換は、データレイクでとてもよく使われる方法です。Parquet は **列ごとに** データを保存するので、`SELECT area_id, COUNT(*)` のように一部の列しか使わないクエリでは、読み込む量が大きく減ります。06 章の COPY と Spectrum の比較と合わせて考えると、理解が深まります。

## 2. トラブルシューティング

データの流れの順に、よくある症状と対処をまとめます。上流（シミュレーター側）から順に確認していくのがコツです。

### シミュレーター・Kinesis

| 症状 | 対処 |
|---|---|
| `NoCredentialsError` や `ExpiredToken` | 02 章の方法で再ログインします |
| `ResourceNotFoundException` | `--stream` の名前と、リージョンが東京（`ap-northeast-1`）になっているかを確認します |
| `ProvisionedThroughputExceededException` | 1 シャードの上限を超えています。`--rate` や `--players` を小さくします |

### Firehose・S3

| 症状 | 対処 |
|---|---|
| S3 にファイルが出てこない | Firehose は **約 60 秒** ためてから書き込みます。1〜2 分待ちます。Firehose の **モニタリング** タブで受信レコード数を確認します |
| 書き込みエラー | ロググループ `/aws/kinesisfirehose/game-log-to-s3` を確認します |

### Flink

| 症状 | 対処 |
|---|---|
| 起動に失敗する、すぐに止まる | ロググループ `/aws/kinesis-analytics/game-log-flink` を確認します。`ClassNotFoundException` や `Could not find any factory for identifier 'kinesis'` が出ていたら、コネクタの jar がありません。02 章の `fetch_flink_connector.py` を実行してから、もう一度 `npx cdk deploy` します |
| `cdk deploy` のときに jar がないという警告が出た | 同じく、jar をダウンロードしてから再デプロイします |
| 起動しているのに結果が出ない | シミュレーターが動いているか確認します。データが止まるとウォーターマークが進まず、ウィンドウが **閉じません**（05 章）。シミュレーターを動かし続けると、1〜2 分で結果が出ます |
| `AccessDenied`（Kinesis） | Flink のロール `game-log-flink-role` に、ストリームの権限があるかを確認します |

### Lambda・DynamoDB

| 症状 | 対処 |
|---|---|
| `watch_hot_areas.py` に何も表示されない | DynamoDB `game-log-hot-areas` に項目があるか、コンソールで確認します。ない場合は、ロググループ `/aws/lambda/game-log-hot-area-writer` でエラーを確認します |
| 古い結果が残っている | TTL による削除は、期限を過ぎてから **少し遅れて** 行われます（最大で数日）。表示側では時刻で絞り込んでいます |

### Redshift Serverless

| 症状 | 対処 |
|---|---|
| `CREATE SCHEMA` や `CREATE EXTERNAL SCHEMA` で `permission denied` | クエリエディタ v2 の **フェデレーションユーザー** に権限がない場合があります。接続を編集し、**データベースのユーザー名とパスワード** を選び、ユーザー名 `admin` と、Secrets Manager のシークレット（名前が `redshift!` で始まり、名前空間 `game-log-ns` のもの）の **パスワード** で接続し直します |
| `COPY` でエラーになる | `sys_load_error_detail` を確認します（`02_copy.sql` の最後のクエリ）。S3 のパスとロール（`IAM_ROLE default`）が正しいかも確認します |
| Spectrum のクエリで 0 件になる | パーティションが登録されていません。`tools/add_partitions.py` を実行するか、`ALTER TABLE … ADD PARTITION` を実行します（`03_spectrum.sql`） |
| 最初のクエリが遅い | Serverless は、しばらく使っていないと最初のクエリで起動に時間がかかることがあります。少し待ちましょう |

### デプロイ

| 症状 | 対処 |
|---|---|
| Redshift のワークグループの作成で、サブネットやアベイラビリティーゾーンのエラー | `infra/cdk.json` の `availabilityZones` を、自分のアカウントで使える東京リージョンの AZ に変えます |
| ベース容量や最大容量のエラー | `infra/cdk.json` の `redshiftBaseCapacity`・`redshiftMaxCapacity` を確認します。最大容量の制約でエラーになる場合は、`redshiftMaxCapacity` を大きく（例：`16`）して再デプロイします |
| `This stack uses assets, so the toolkit stack must be deployed` | `npx cdk bootstrap` を実行していません（03 章） |

---

## おつかれさまでした

この教材では、ゲームのプレイログを題材に、**リアルタイムの集計（ホットパス）** と **ためたデータの分析（コールドパス）** の両方を作りました。

- Kinesis Data Streams で、大量のイベントを受け止める
- Managed Service for Apache Flink で、ウィンドウ集計をリアルタイムに行う
- Firehose と S3 で、生ログをデータレイクにためる
- Redshift Serverless で、COPY・Spectrum・スタースキーマを使い分けて分析する
- SQL で、継続率や離脱ポイントを見つける

ここで学んだ「流れてくるデータをその場で集計する」「ためたデータを後から分析する」という考え方は、ゲームだけでなく、Web サイトのアクセスログや IoT のセンサーデータなど、多くの場面で使われています。

> [!CAUTION]
> まだ後片付けをしていない人は、**今すぐ** [08 後片付け](08-cleanup.md) を実施してください。Flink アプリと Kinesis のシャードは、使っていなくても料金がかかり続けます。

[← 08 後片付け](08-cleanup.md) ｜ [目次](../README.md)
