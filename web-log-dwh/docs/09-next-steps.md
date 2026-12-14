# 09 発展課題とトラブルシューティング

[← 08 後片付け](08-cleanup.md) ｜ [目次](../README.md)

## 発展課題

難しさの目安：★ かんたん ／ ★★ ふつう ／ ★★★ チャレンジ

### ★ 自分で分析の問いを立てる

次のような問いを、SQL で答えてみましょう。

- 検索された言葉のランキング（ヒント：`url_extract_parameter(path, 'q')` は `path` が `/search?q=…` のときに使えます。`path` に `https://shop.example` を付けて URL にしてから使いましょう）
- **リピーター**（2 日以上訪れた `visitor_id`）の割合
- ブログ記事から商品ページに進んだ人の割合（`referrer` に `/blog/` を含む商品ページのアクセス）
- 404 が多い URL と、そこへのリファラ（リンク切れを見つける）

### ★ 生成するデータを変えてみる

`generate_logs.py` の `HOUR_WEIGHTS`（時間帯ごとの多さ）や `NEXT`（次のページへ進む確率）を変えて、新しい日付のログを送ってみましょう。たとえば「カートから購入手続きへ進む確率を上げる」と、ファネルの CVR がどう変わるかを確認できます。

```bash
python generate_logs.py --days 1 --end-date 2026-12-20 --seed 7
```

> [!NOTE]
> 送るたびに Firehose の料金がかかります。日数・訪問数は小さめにしましょう。新しい日付のパーティションは、`MSCK REPAIR TABLE` で追加します（05 章）。

### ★★ パーティション射影 (Partition Projection) を使う

新しい日のログが届くたびに、Crawler や `MSCK REPAIR TABLE` でパーティションを登録するのは面倒です。**パーティション射影** を使うと、「`dt` は 2026-01-01 から今日までの日付」というルールをテーブルに書いておくだけで、Athena が **登録なしで** パーティションを計算してくれます。

```sql
CREATE EXTERNAL TABLE access_logs_projected (
  ts string, visitor_id string, session_id string, user_id string, method string, path string,
  page_type string, status int, bytes int, response_ms int, referrer string, user_agent string,
  device string, ip string, source string
)
PARTITIONED BY (dt string)
STORED AS PARQUET
LOCATION 's3://weblog-dwh-data-<アカウントID>/parquet/'
TBLPROPERTIES (
  'projection.enabled' = 'true',
  'projection.dt.type' = 'date',
  'projection.dt.format' = 'yyyy-MM-dd',
  'projection.dt.range' = '2026-01-01,NOW',
  'storage.location.template' = 's3://weblog-dwh-data-<アカウントID>/parquet/dt=${dt}'
);
```

作ったテーブルで 05 章のクエリを実行し、`access_logs_parquet` と同じ結果になることを確かめましょう。

### ★★ 複数行を 1 レコードにまとめて送る

Firehose の料金は 1 レコードごとに 5 KB 単位で切り上げられます。`generate_logs.py` を改造して、**10 行ずつ改行で区切って 1 レコードにまとめて** 送ってみましょう。

- ヒント 1：動的パーティショニングを使っている Firehose で、1 レコードに複数の JSON を入れる場合は、**マルチレコードの集約解除（RecordDeAggregation）** の処理を追加する必要があります（CDK の `firehose.RecordDeAggregationProcessor.json()` など）。
- ヒント 2：設定を変えたら `npx cdk deploy` で反映します。Firehose のモニタリングで、受信レコード数・バイト数がどう変わるか確認しましょう。

### ★★ 可視化する

Athena の結果を、グラフで見られるようにしてみましょう。

| 方法 | 内容 |
|---|---|
| 表計算ソフト | Athena の結果を CSV でダウンロードしてグラフにする（いちばん手軽） |
| **Amazon Quick Sight** | AWS の BI ツール（旧 Amazon QuickSight。現在は Amazon Quick Suite の機能の 1 つ）。Athena をデータソースにしてダッシュボードを作る。**ユーザーごとの月額料金がかかる** ので、試す前に講師に相談しましょう |
| Redshift のクエリエディタ v2 | 結果の右側の **グラフ (Chart)** ボタンで、簡単なグラフを作れる |

### ★★★ Apache Iceberg で「行の更新」ができるデータレイクにする

データレイク（S3 のファイル）は、行の **更新・削除** が苦手です。**Apache Iceberg** というテーブル形式を使うと、S3 の Parquet ファイルのまま、`UPDATE`・`DELETE`・過去の時点のデータの参照（タイムトラベル）ができるようになります。データレイクと DWH の良いところを合わせた **レイクハウス** の代表的な技術です。

- Firehose には、**Iceberg テーブルに直接書き込む** 機能があります。
- Athena で `CREATE TABLE … TBLPROPERTIES ('table_type' = 'ICEBERG')` としてテーブルを作り、`INSERT INTO … SELECT … FROM access_logs_parquet` でデータを移してみましょう。
- 「障害の時間帯のログに `incident = true` という印を付ける」といった `UPDATE` を試してみましょう。

### ★★★ 定期的な集計を自動化する

「毎朝 6 時に前日の PV・UU・CVR を集計して、別のテーブルに保存する」しくみを作ってみましょう。

| アイデア | 使うサービス |
|---|---|
| Athena の集計結果をテーブルに保存する | Athena の `CREATE TABLE AS SELECT` (CTAS) / `INSERT INTO` |
| 毎朝決まった時刻に実行する | **EventBridge Scheduler** + **Lambda**（または Step Functions） |
| Redshift で定期的に集計する | Redshift の **スケジュールされたクエリ**、**マテリアライズドビュー** |

---

## トラブルシューティング

> [!TIP]
> 困ったときは、**データの流れの上流から順番に** 確認しましょう。
> 生成スクリプト / 自作サイト → Firehose → S3 → Glue Crawler（Data Catalog）→ Athena / Redshift

### デプロイ

| 症状 | 原因と対処 |
|---|---|
| `cdk deploy` で `weblog-dwh-data-… already exists` | 同じ名前のバケットが残っています。以前のスタックの削除に失敗していないか確認し、バケットを空にして削除してから再デプロイします |
| Redshift のワークグループの作成で失敗する（容量・サブネットのエラー） | CloudFormation のイベントタブでメッセージを確認します。リージョンが東京か、4 RPU に対応したリージョンかを確認します。アカウントで初めて Redshift Serverless を使う場合、少し待ってから再デプロイすると成功することがあります |
| Firehose の作成で失敗する | イベントタブのメッセージを確認します。Glue のテーブル `firehose_schema` の作成が先に終わっている必要があります（CDK が順番を制御しています） |
| シークレットが「削除予定」で作れない | 08 章の「うまく削除できないとき」を参照してください |

### ログの送信・S3

| 症状 | 原因と対処 |
|---|---|
| `ResourceNotFoundException`（送信時） | Firehose の名前が違うか、リージョンが違います。`aws configure get region` が `ap-northeast-1` か確認します |
| `失敗 N 件` と表示された | スロットリングで送り直しきれなかったレコードがあります。件数が少なければ、そのままでも分析に大きな影響はありません。多い場合は `--workers 1` にして、**失敗した日だけ**（`--days 1 --end-date 翌日の日付`）を送り直します |
| 途中で止まってしまった（`Ctrl + C` など） | 表示された日付までは送信済みです。残りの日だけを `--days` と `--end-date` で指定して送ります。同じ日を 2 回送ると件数が 2 倍になるので注意します |
| S3 にファイルができない | 1〜2 分待ちます。Firehose のモニタリングで **受信レコード数** が増えているか、`/aws/kinesisfirehose/weblog-dwh-parquet` のロググループにエラーがないか確認します |
| `errors/` フォルダにファイルができた | 形式変換や動的パーティショニングに失敗したレコードです。ファイルをダウンロードすると、エラーの理由（`errorMessage`）と元のデータが確認できます。ログに `ts` がない・形式が違う、などが原因です |
| `dt=` のフォルダの名前がおかしい | `ts` の形式が `YYYY-MM-DD HH:MM:SS` になっていない可能性があります。`.ts[0:10]` は先頭 10 文字を取り出すだけなので、形式がずれると日付になりません |

### Glue Crawler・Athena

| 症状 | 原因と対処 |
|---|---|
| Crawler を実行してもテーブルができない | S3 にファイルがあるか確認します。Crawler の **実行の詳細** と、CloudWatch のロググループ `/aws-glue/crawlers` を確認します |
| テーブル名が `access_logs_parquet` ではなく `access_logs_xxxxxxxx` のようになった | フォルダ構成の解釈が想定と違っています。テーブルの **場所 (Location)** を確認し、05 章以降の SQL のテーブル名を実際の名前に読み替えてください |
| `HIVE_PARTITION_SCHEMA_MISMATCH` | パーティションごとに列の型が違うと判定されました。この教材の Crawler は、パーティションがテーブルのスキーマを引き継ぐ設定にしています。Crawler をもう一度実行しても直らない場合は、Glue コンソールでテーブルを削除してから Crawler を実行し直します |
| 「出力場所が指定されていない」というエラー | ワークグループが `primary` のままです。`weblog-dwh-wg` に切り替えます（05 章） |
| `Query exhausted resources` / スキャン量の上限で止まった | `bytesScannedCutoffPerQuery`（1 GB）を超えました。`WHERE dt = …` で絞り込むか、必要な列だけを `SELECT` します |
| 自分のアクセス（`source = 'live'`）が見つからない | 今日のパーティションが未登録です。`MSCK REPAIR TABLE access_logs_parquet;` を実行します。Firehose のバッファ（最大 60 秒）も待ちます |
| `access_logs_json` の件数が `access_logs_parquet` と違う | 片方の Firehose への送信だけが失敗した可能性があります。`generate_logs.py` の最後の「成功 / 失敗」の表示を確認します |
| `Insufficient Lake Formation permission(s)` | アカウントで Lake Formation が有効です。講師に相談し、データベース `weblog_db` への権限を付与してもらいます |

### Redshift Serverless

| 症状 | 原因と対処 |
|---|---|
| クエリエディタ v2 で接続できない | ユーザー名は `admin`、データベースは `dev` です。パスワードは、`get-secret-value` の結果の `"password"` の値 **だけ** を入力します |
| COPY で `Access denied` / `S3ServiceException` | バケット名の `<アカウントID>` を書き換えたか確認します。`IAM_ROLE default` が使えない場合は、03 章の Outputs の `RedshiftRoleArn` を `IAM_ROLE 'arn:aws:iam::…'` と直接書きます |
| COPY で列の数・型が合わないエラー | `access_logs` の列の順番と型が、`01_create_table.sql` と同じか確認します。`SELECT * FROM sys_load_error_detail` で詳細を確認します |
| Spectrum で `Table not found` | 05 章で Crawler を実行してテーブルを作ったか確認します。外部スキーマのデータベース名は `weblog_db` です |
| `Usage limit exceeded` / クエリが実行できない | 07 章で設定した使用量の上限に達しました。翌日まで待つか、講師に相談して上限を見直します |
| 2 回目のクエリが一瞬で終わる | 結果のキャッシュです。`SET enable_result_cache_for_session TO off;` を実行してから比べます |

---

## おつかれさまでした 🎉

この教材では、**ログを集める → データレイクにためる → カタログに登録する → SQL で分析する → DWH と比べる** という、データ分析基盤の一連の流れを体験しました。「どの形式で保存するか」「どう分けて置くか」「どのエンジンで分析するか」で、速さと料金が大きく変わることも、自分の手で確かめました。この考え方は、Web のアクセスログだけでなく、ゲームのプレイログ、IoT のセンサーデータ、業務システムのデータなど、あらゆるデータの分析で役立ちます。

> [!CAUTION]
> まだの場合は、必ず [08 後片付け](08-cleanup.md) を実施してください。

[← 08 後片付け](08-cleanup.md) ｜ [目次](../README.md)
