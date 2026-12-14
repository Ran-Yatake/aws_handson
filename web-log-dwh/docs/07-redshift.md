# 07 Redshift Serverless と比べよう

[← 06 JSON と Parquet](06-format-compare.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)

## この章のゴール

- Redshift Serverless の **名前空間・ワークグループ・RPU** と、料金のしくみを説明できる
- **使用量の上限** を設定して、使いすぎを防げる
- **COPY** で S3 のデータを Redshift に取り込み、**Spectrum** で S3 のデータを直接読める
- **ソートキー** と **分散スタイル** の役割を説明できる
- Athena と Redshift の **速さ・料金・使い勝手** を比べて、使い分けを説明できる

> [!CAUTION]
> Redshift Serverless は、**クエリを実行している間、RPU 時間で課金** されます。**1 回のクエリでも最低 60 秒ぶん** の料金がかかります。この章は、**必ず「2. 使用量の上限を設定する」から** 始めてください。

---

## 1. Redshift Serverless のしくみ

![Redshift の COPY と Spectrum](../images/redshift-architecture.svg)

| 部品 | 役割 | この教材での名前 |
|---|---|---|
| **名前空間 (Namespace)** | データベース・テーブル・ユーザーなど「データ」の入れ物 | `weblog-dwh`（データベース `dev`） |
| **ワークグループ (Workgroup)** | クエリを実行する「計算資源」 | `weblog-dwh`（ベース容量 4 RPU） |
| **RPU** | 計算能力の単位（1 RPU = メモリ 16 GB） | 負荷に応じて自動で増減 |
| **マネージドストレージ** | Redshift の中のテーブルのデータの置き場所 | COPY で取り込んだデータ |

- **プロビジョンド**（従来型）の Redshift は、サーバー（ノード）を借りるので、**使っていなくても 1 時間ごとに課金** されます。
- **Serverless** は、**クエリを実行している間だけ** 計算の料金（RPU 時間）がかかります。何もしていないときは、ストレージの料金だけです。
- Serverless では、**Spectrum（S3 を直接読むクエリ）の料金も RPU 時間に含まれます**（プロビジョンドでは、スキャン量に応じて別に課金されます）。

## 2. 使用量の上限を設定する（必ず実施）

うっかり重いクエリを何度も実行しても料金がふくらまないように、**1 日に使える RPU 時間の上限** を設定します。

1. **Amazon Redshift** → 左のメニューの **Redshift Serverless** → **ワークグループの設定** → `weblog-dwh` を開きます。
2. **制限 (Limits)** タブ → **使用制限 (Usage limits)** の **使用制限を管理** をクリックします。
3. **制限を追加** で、次のように設定して保存します。

| 項目 | 値 |
|---|---|
| 頻度 (Frequency) | **日次 (Daily)** |
| 使用制限（RPU 時間） | **2** |
| アクション | **ユーザークエリをオフにする (Turn off user queries)** |

CLI で設定することもできます。

```bash
WG_ARN=$(aws redshift-serverless get-workgroup --workgroup-name weblog-dwh --query workgroup.workgroupArn --output text)
aws redshift-serverless create-usage-limit --resource-arn "$WG_ARN" \
  --usage-type serverless-compute --amount 2 --period daily --breach-action deactivate
```

> [!TIP]
> Windows の PowerShell では、1 行目を `$WG_ARN = aws redshift-serverless get-workgroup --workgroup-name weblog-dwh --query workgroup.workgroupArn --output text` とし、2 行目の `\` を消して 1 行で実行してください。

> [!NOTE]
> 上限に達すると、その日はクエリが実行できなくなります（翌日に元に戻ります）。教材の手順どおりなら、2 RPU 時間に達することはまずありません。

## 3. クエリエディタ v2 で接続する

### パスワードを取り出す

管理者ユーザー `admin` のパスワードは、Secrets Manager に保存されています。

```bash
aws secretsmanager get-secret-value --secret-id weblog-dwh/redshift-admin --query SecretString --output text
```

```json
{"password":"Ab3#xY...","username":"admin"}
```

> [!CAUTION]
> このパスワードは **管理者のパスワード** です。チャットやスクリーンショットで共有しないでください。

### 接続する

1. **Amazon Redshift** → 左のメニューの **クエリエディタ v2** を開きます（新しいタブで開きます）。初めての場合は、アカウントの設定画面が表示されることがあります。そのまま **設定** で進めてかまいません。
2. 左側のツリーの **Serverless: weblog-dwh** をクリックします。
3. 接続の画面で、**データベースのユーザー名とパスワード** を選び、次のように入力して **接続を作成** します。

| 項目 | 値 |
|---|---|
| データベース | `dev` |
| ユーザー名 | `admin` |
| パスワード | 取り出したパスワード（`"` は含めない） |

4. ツリーに `dev` が表示されたら接続成功です。右側のエディタの上で、接続先が **weblog-dwh** / **dev** になっていることを確認します。

> [!NOTE]
> この教材では分かりやすさのため、管理者ユーザーとパスワードで接続しています。本番では、**IAM の認証情報で接続する（フェデレーションユーザー）** などの方法で、パスワードを使わないようにするのが一般的です。

## 4. テーブルを作る（ソートキーと分散スタイル）

`sql/redshift/01_create_table.sql` の中身をエディタに貼り付けて、**実行 (Run)** します。

```sql
CREATE TABLE IF NOT EXISTS access_logs (
  ts           VARCHAR(19),
  visitor_id   VARCHAR(64),
  ...
  source       VARCHAR(16)
)
DISTSTYLE AUTO
SORTKEY (ts);
```

Athena（データレイク）では、テーブルは「S3 のファイルの読み方」を登録するだけでした。Redshift（DWH）では、データを **自分の中に取り込む** ので、**どう並べて、どう配るか** を決められます。

![ソートキーと分散スタイル](../images/dist-sort.svg)

### ソートキー (SORTKEY)

- データを **指定した列の順番に並べて** 保存します。今回は日時の `ts` です。
- Redshift は、データを **ブロック**（1 MB ずつのかたまり）に分け、ブロックごとに **最小値と最大値** を覚えています（**ゾーンマップ**）。`WHERE ts BETWEEN '2026-12-05 00:00:00' AND '2026-12-05 23:59:59'` のように絞り込むと、範囲に入らないブロックを **読まずに飛ばせる** ので速くなります。
- Parquet の統計情報や、Athena のパーティションと **同じ考え方** です。

### 分散スタイル (DISTSTYLE)

Redshift は、データを複数の **スライス**（処理の担当者）に分けて、並列に処理します。どう配るかを決めるのが **分散スタイル** です。

| 分散スタイル | 配り方 | 向いているテーブル |
|---|---|---|
| **AUTO** | Redshift がデータの量を見て自動で選ぶ | 迷ったらこれ（今回） |
| **EVEN** | 順番に均等に配る | 結合 (JOIN) をあまりしない大きなテーブル |
| **KEY** | 指定した列の値が同じ行を、同じスライスに集める | 同じ列でよく結合する大きなテーブル同士 |
| **ALL** | すべてのスライスに丸ごとコピーする | 商品マスターのような小さなテーブル |

> [!TIP]
> Redshift には、よく実行されるクエリを見てソートキーや分散スタイルを自動で調整する **自動テーブル最適化** の機能もあります。最初は `AUTO` で始めて、遅いクエリが出てきたら見直すのが現実的です。

## 5. COPY で S3 のデータを取り込む

`sql/redshift/02_copy.sql` を開き、**`<アカウントID>` を自分のアカウント ID に書き換えて** から実行します。

```sql
COPY access_logs
FROM 's3://weblog-dwh-data-<アカウントID>/parquet/'
IAM_ROLE default
FORMAT AS PARQUET;
```

- **COPY** は、S3 のファイルを Redshift のテーブルに **並列で一気に取り込む** 命令です。1 行ずつ `INSERT` するより、ずっと速く取り込めます。
- `IAM_ROLE default`：03 章の ⑧-2 で作った、S3 を読む権限を持つ IAM ロールを使います。
- `FORMAT AS PARQUET`：Parquet のファイルを、**列の順番どおりに** テーブルの列に入れます。テーブルの列の順番を Firehose のスキーマと同じにしたのは、このためです。

続けて、件数を確認します。

```sql
SELECT count(*) FROM access_logs;
```

Athena の `SELECT count(*) FROM access_logs_parquet` と同じ件数になっていれば OK です。COPY にかかった時間も、ワークシート 3 に記入しておきましょう。

> [!NOTE]
> `dt` 列は、Parquet のファイルの中ではなく **フォルダ名** にあるので、COPY では取り込まれません。Redshift では `LEFT(ts, 10)` で日付を求めます。

## 6. Spectrum で S3 を直接読む

`sql/redshift/03_spectrum.sql` を実行します。

```sql
CREATE EXTERNAL SCHEMA IF NOT EXISTS weblog_lake
FROM DATA CATALOG
DATABASE 'weblog_db'
IAM_ROLE default;
```

- **外部スキーマ** は、Glue Data Catalog のデータベース `weblog_db` を、Redshift から見えるようにする「窓」です。
- これで、Crawler が作った `access_logs_parquet` などを、`weblog_lake.access_logs_parquet` という名前で読めるようになります。データは **S3 に置いたまま** です。

```sql
SELECT dt, count(*) FROM weblog_lake.access_logs_parquet GROUP BY dt ORDER BY dt;
```

**Redshift Spectrum** を使うと、Redshift の中のテーブルと S3 のデータを、**1 つの SQL で組み合わせる**（JOIN する）こともできます。たとえば「最近 1 か月のログは Redshift に、古いログは S3 に置いて、まとめて集計する」といった使い方ができます。

## 7. 同じクエリで比べる（ワークシート）

`sql/redshift/04_queries.sql` の **Q1〜Q4** を 1 つずつ実行し、Athena でも同じ内容のクエリ（05 章の 01・03・05 など）を実行して、比べてみましょう。

```sql
-- 公平に比べるため、結果のキャッシュを切っておく
SET enable_result_cache_for_session TO off;
```

> [!IMPORTANT]
> Redshift は、同じクエリの結果を **キャッシュ** して、2 回目以降は一瞬で返します。比較のときは、最初にこの `SET` を実行してください。Athena は、標準では結果を再利用しません。

### 実行時間と料金を調べる

- **Athena**：結果の上の **実行時間** と **スキャンしたデータ** を見ます。
- **Redshift**：結果の下に表示される **経過時間 (Elapsed time)** を見ます。より正確には、`sql/redshift/05_usage.sql` の 1 つ目のクエリで、直近のクエリの実行時間（ミリ秒）を確認できます。

Redshift Serverless の料金は、`05_usage.sql` の 2・3 つ目のクエリで分かる **課金された RPU 時間** から計算できます。

```sql
SELECT ROUND(SUM(charged_seconds) / 3600.0, 3) AS rpu_hours_today
FROM sys_serverless_usage
WHERE start_time >= TRUNC(GETDATE());
```

```text
料金 ≒ RPU 時間 × 1 RPU 時間あたりの単価
```

単価は、Redshift の料金ページで **東京リージョンの Serverless の「RPU 時間あたりの料金」** を確認してください。

### 📝 ワークシート 3：Athena と Redshift の比較

| クエリ | Athena (Parquet) 実行時間 | Athena スキャン量 | Redshift（中のテーブル）実行時間 | Redshift Spectrum 実行時間 |
|---|---|---|---|---|
| Q1 日別の PV・UU | | | | |
| Q2 エラー率ワースト 20 | | | | |
| Q3 ファネル | | | | |
| Q4 1 日に絞った集計 | | | | |

| 項目 | Athena | Redshift Serverless |
|---|---|---|
| 準備にかかった時間（Crawler / COPY など） | | |
| 今日の料金の目安（スキャン量 or RPU 時間 × 単価） | | |

> [!TIP]
> 今回のデータは約 45 万行（数百 MB）と、DWH にとっては **とても小さい** データです。そのため、Redshift の速さが目立たなかったり、「1 クエリ最低 60 秒」の料金のほうが目立ったりするかもしれません。データが何億行にもなり、同じ集計を何度も実行するほど、DWH の良さが出てきます。

## 8. 比べてみて分かること

| 観点 | Athena（データレイク） | Redshift Serverless（DWH） |
|---|---|---|
| 準備 | Crawler でテーブルを登録するだけ | テーブル設計と COPY が必要 |
| 速さ | 形式・パーティションしだい。1 回ごとに S3 を読む | 取り込み済みのデータは速い。ソートキーやキャッシュが効く |
| 料金 | **スキャン量**。たまに使うなら安い | **RPU 時間**。たくさん・何度も使うなら有利 |
| 同時に使う人が多い | 1 人ひとりのクエリが別々に課金 | 同じ計算資源を共有。キャッシュも効く |
| データの更新 | ファイルを追加するだけ（行の更新は苦手） | `UPDATE`・`DELETE` ができる |
| 向いている使い方 | 大量のログをためて、ときどき・その場で分析 | ダッシュボードや定期レポートなど、決まった集計を何度も |

---

## ✅ チェックリスト

- [ ] 使用量の上限（1 日 2 RPU 時間）を設定した
- [ ] クエリエディタ v2 で `weblog-dwh` に接続できた
- [ ] `access_logs` テーブルを作り、COPY で取り込んだ件数が Athena と一致した
- [ ] 外部スキーマ `weblog_lake` を作り、Spectrum で S3 のデータを読めた
- [ ] ワークシート 3 を記入し、Athena と Redshift の違いを説明できる

## 💡 考えてみよう

1. 「毎朝、前日のアクセスログの集計をダッシュボードに表示し、社員 100 人が 1 日に何度も見る」場合、Athena と Redshift のどちらを使いますか？ 理由も考えましょう。
2. Redshift の `access_logs` に、新しい日のログを毎日追加するには、どうすればよいでしょうか？
3. ソートキーを `ts` ではなく `visitor_id` にすると、Q4（1 日に絞った集計）の速さはどうなるでしょうか？

<details>
<summary>解答例</summary>

1. **Redshift**（または、集計結果だけを Redshift に置く）が向いています。同じ集計を何度も実行するので、Athena だと見るたびにスキャン量の料金がかかります。Redshift なら、取り込み済みのデータを速く集計でき、結果のキャッシュも効きます。逆に、「たまにしか見ない」なら Athena のほうが安く済みます。
2. 新しい日のフォルダだけを指定して COPY します（例：`FROM 's3://…/parquet/dt=2026-12-08/'`）。毎日決まった時刻に実行するには、Redshift の **スケジュールされたクエリ** や、EventBridge Scheduler から **Redshift Data API** を呼ぶ方法があります。
3. 日時の順に並んでいないので、ゾーンマップで飛ばせるブロックが減り、**ほぼ全部のブロックを読む** ことになります。そのため遅くなります。ソートキーは「よく絞り込みに使う列」を選ぶのが基本です。

</details>

[← 06 JSON と Parquet](06-format-compare.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)
