# 06 Redshift Serverless に取り込もう

[← 05 Flink でリアルタイム集計](05-flink-window.md) ｜ [目次](../README.md) ｜ [次へ：07 SQL で分析・可視化 →](07-analyze-visualize.md)

## この章のゴール

- **Redshift クエリエディタ v2** で Redshift Serverless に接続し、SQL を実行できる
- **COPY** と **Redshift Spectrum** のちがいを説明できる
- **スタースキーマ**（ファクトとディメンション）を作れる

> [!NOTE]
> Redshift Serverless は、**クエリを実行している時間 × RPU** で課金されます。この章の SQL を一通り実行しても、ほとんどの場合 **数十円〜百円程度** です。同じ重いクエリを何十回も繰り返さないようにしましょう。

---

## 1. クエリエディタ v2 で接続する

1. コンソールで **Amazon Redshift** を開き、左のメニューの **クエリエディタ v2** をクリックします（新しいタブで開きます）。
2. 左側のツリーに **Serverless: game-log-wg** が表示されます。クリックすると、接続方法を聞かれます。
3. **フェデレーションユーザー (Federated user)** を選び、データベース名が `dev` になっていることを確認して **接続を作成** をクリックします。
4. ツリーに `dev` データベースが表示されれば接続完了です。

> [!NOTE]
> **フェデレーションユーザー** は、いまコンソールにログインしている IAM のユーザー（またはロール）の権限で、パスワードなしで Redshift にログインする方法です。Redshift の中では `IAM:ユーザー名` のようなユーザーとして扱われ、この章で作るテーブルの **持ち主** になります。

右側のエディタに SQL を書き、**実行 (Run)** をクリック（または `Ctrl + Enter`）すると、結果が下に表示されます。

> [!TIP]
> 複数の SQL を書いたときは、**実行したい SQL を選択してから** 実行すると、その部分だけが実行されます。この章では、`sql/` フォルダのファイルを開き、**1 つずつコピーして実行** していきましょう。

## 2. テーブルを作る（`sql/01_create_tables.sql`）

`sql/01_create_tables.sql` の中身を、上から順番に実行します（全体を貼り付けて **実行** してもかまいません）。

| テーブル | 種類 | 役割 |
|---|---|---|
| `game.stg_events` | ステージング | S3 の JSON をそのままの形で読み込む「仮置き場」 |
| `game.fact_events` | ファクト | 1 行 = 1 イベント（日本時間・日付キー付き） |
| `game.dim_player` | ディメンション | プレイヤー（始めた日、最高レベル、課金額…） |
| `game.dim_area` | ディメンション | エリア（16 マス。ゲームの設定なので手で登録） |
| `game.dim_date` | ディメンション | 日付（曜日・週末かどうか） |

最後の `SELECT * FROM game.dim_area` で、16 エリアが表示されれば OK です。

## 3. COPY と Spectrum

![COPY と Redshift Spectrum のちがい](../images/copy-vs-spectrum.svg)

S3 のファイルを Redshift で使う方法は 2 つあります。

| | COPY | Redshift Spectrum |
|---|---|---|
| どうやって | Redshift の中に **取り込む** | S3 にあるまま **その場で読む** |
| テーブル | 普通のテーブル（`game.stg_events`） | 外部テーブル（`spectrum.raw_events`） |
| 速さ | 何度もクエリするなら速い | 毎回 S3 を読むので、大量だと遅め |
| 新しいファイル | COPY し直しが必要 | パーティションを登録すればすぐ読める |
| 向いている使い方 | よく使うデータを整えて分析 | 生ログをちょっと確認、めったに使わない古いデータ |

この教材では、**COPY でスタースキーマを作って分析** し、**今日のデータの確認に Spectrum** を使います。

## 4. COPY で取り込む（`sql/02_copy.sql`）

`sql/02_copy.sql` を開き、`game-log-lake-123456789012` を **自分のバケット名**（03 章の `LakeBucketName`）に置き換えてから実行します。

```sql
TRUNCATE game.stg_events;

COPY game.stg_events
FROM 's3://game-log-lake-123456789012/raw/'
IAM_ROLE default
FORMAT AS JSON 'auto'
REGION 'ap-northeast-1';
```

- **`FROM 's3://…/raw/'`**：`raw/` で始まるファイルを **すべて** 読み込みます（過去 14 日分 + Firehose が書いた今日の分）。
- **`IAM_ROLE default`**：CDK で名前空間に設定した **デフォルトの IAM ロール**（`game-log-redshift-role`）の権限で S3 を読みます。
- **`FORMAT AS JSON 'auto'`**：JSON のキー（`event_type` など）と **同じ名前の列** に値を入れます。
- **`TRUNCATE`**：COPY は「追記」なので、やり直すときに同じイベントが 2 重に入らないよう、先に空にしています。

実行できたら、続く `SELECT` で件数を確認しましょう。10 万件ほど入っていれば OK です。

```text
 event_type |  cnt
------------+-------
 kill       | 45xxx
 move       | 45xxx
 death      |  5xxx
 …
```

> [!NOTE]
> COPY がエラーになった場合は、`02_copy.sql` の最後の `sys_load_error_detail` の SQL で、どのファイルの何行目で失敗したかを確認できます。

## 5. Spectrum で S3 をそのまま読む（`sql/03_spectrum.sql`）

### 5-1. 外部スキーマを作る

```sql
CREATE EXTERNAL SCHEMA IF NOT EXISTS spectrum
FROM DATA CATALOG
DATABASE 'game_log_raw'
IAM_ROLE default;
```

CDK で作った **Glue データカタログ** のデータベース `game_log_raw` を、Redshift の中で `spectrum` という名前のスキーマとして使えるようにします。テーブル `raw_events` の定義（列・場所・形式）も CDK で登録済みです。

### 5-2. パーティションを登録する

外部テーブル `raw_events` は `dt`（日付）で **パーティション分割** されていますが、**どの日付のフォルダがあるか** は自動では登録されません。まず、今日の分を 1 つだけ **手で** 登録してみましょう（日付とバケット名は自分の環境に合わせます）。

```sql
ALTER TABLE spectrum.raw_events
ADD IF NOT EXISTS PARTITION (dt = '2026-12-08')
LOCATION 's3://game-log-lake-123456789012/raw/dt=2026-12-08/';
```

日付は 15 個ほどあるので、残りは **スクリプトでまとめて登録** します。PC のターミナル（`tools` フォルダ、仮想環境を有効にした状態）で実行します。

```bash
python add_partitions.py --bucket game-log-lake-123456789012
```

```text
S3 の日付フォルダ: 15 個 / 登録済み: 1 個 / 新しく登録: 14 個
登録: dt=2026-11-24
…
```

`03_spectrum.sql` の `svv_external_partitions` の SQL で、登録されたパーティションを確認できます。

> [!TIP]
> 日付をまたいで Firehose が新しいフォルダを作ったら、`add_partitions.py` をもう一度実行します。何度実行しても大丈夫です（登録済みの日付はスキップします）。AWS Glue の **クローラー** を使って自動で登録する方法もあります（09 章）。

### 5-3. S3 に直接 SQL を投げる

```sql
SELECT dt, event_type, COUNT(*) AS cnt
FROM spectrum.raw_events
WHERE dt >= '2026-12-01'
GROUP BY dt, event_type
ORDER BY dt, cnt DESC;
```

- **`WHERE dt >= …`** でパーティションを絞ると、関係のない日付のフォルダは **読まずに済みます**。
- 05 章でシミュレーターを動かしていれば、**今日のデータ（Firehose が数分前に書いたファイル）も、COPY し直さずに見える** ことを確認しましょう。

最後の `sys_external_query_detail` の SQL で、Spectrum が読んだファイル数やパーティション数（`total_partitions` と `qualified_partitions`）を確認できます。`WHERE dt = …` を付けたときと付けないときで比べてみましょう。

## 6. スタースキーマを作る（`sql/04_build_star.sql`）

![スタースキーマ](../images/star-schema.svg)

分析しやすいように、**スタースキーマ** に整えます。

- **ファクト（事実）テーブル**：「何が起きたか」を 1 行ずつ記録した、行数の多い表。数えたり合計したりする対象です。
- **ディメンション（切り口）テーブル**：「誰が」「どこで」「いつ」を説明する表。ファクトをグループ分けするのに使います。

`sql/04_build_star.sql` を実行します。ポイントを見てみましょう。

```sql
CONVERT_TIMEZONE('UTC', 'Asia/Tokyo', TIMESTAMP 'epoch' + s.ts / 1000.0 * INTERVAL '1 second') AS event_ts,
ROW_NUMBER() OVER (PARTITION BY s.event_id ORDER BY s.ts) AS rn
```

- **`TIMESTAMP 'epoch' + 秒数`**：UNIX 時間（1970 年 1 月 1 日からの秒数）を日時に直す、Redshift の定番の書き方です。`ts` はミリ秒なので 1000 で割ります。
- **`CONVERT_TIMEZONE`**：UTC を **日本時間** に直します。「何日に遊んだか」は日本時間で数えたいからです。
- **`ROW_NUMBER() … WHERE rn = 1`**：同じ `event_id` が 2 回入っていたら 1 件だけ残します（重複の除去）。

```sql
MIN(CASE WHEN event_type = 'login' THEN TRUNC(event_ts) END) AS first_login_date,
```

- `dim_player` の **`first_login_date`（始めた日）** は、07 章のリテンション分析で「同じ日に始めた人のグループ（コホート）」を作るのに使います。

最後の確認の SQL で、4 つのテーブルの件数と、ファクトを 3 つのディメンションと JOIN した結果が表示されれば完成です。

```text
 table_name  | count
-------------+--------
 fact_events | 10xxxx
 dim_player  |    6xx
 dim_date    |     15
 dim_area    |     16
```

> [!NOTE]
> スタースキーマを作った後にシミュレーターでデータを追加した場合は、`02_copy.sql` → `04_build_star.sql` の順にもう一度実行すると、最新の状態に作り直せます。

---

## ✅ チェックリスト

- [ ] クエリエディタ v2 で `game-log-wg` に接続できた
- [ ] COPY で `game.stg_events` に 10 万件ほど取り込めた
- [ ] 外部スキーマ `spectrum` を作り、パーティションを登録した
- [ ] Spectrum で今日のデータを確認できた
- [ ] `04_build_star.sql` でスタースキーマができた

## 💡 考えてみよう

1. `stg_events` から直接分析せずに、わざわざスタースキーマ（`fact_events` と `dim_*`）を作るのはなぜでしょうか？
2. `dim_area` は、ログから作らずに **手で登録** しています。なぜでしょうか？
3. 1 年分のログが溜まったとします。「直近 3 か月は COPY で取り込み、それより古いものは Spectrum で読む」という使い分けには、どんな良いことがあるでしょうか？

<details>
<summary>解答例</summary>

1. 時刻の変換（UTC → 日本時間）や重複の除去を 1 回だけ行っておけば、分析のたびに同じ処理を書かずに済みます。また、「プレイヤーの始めた日」「エリアの推奨レベル」のような **切り口の情報** を別の表にまとめておくと、どんな質問にも「ファクトにディメンションを JOIN する」という同じ形で答えられます。
2. エリアの名前や推奨レベルは **ゲームの設定（マスターデータ）** で、ログには入っていないからです。ログに一度も出てこないエリア（誰も行っていないエリア）も、分析の切り口として表に入れておきたい、という理由もあります。
3. よく使う最近のデータは Redshift の中にあるので速く分析でき、めったに使わない古いデータは S3 に置いたままなので **保存料金を安く** 抑えられます。必要なときだけ Spectrum で読めば、古いデータを捨てずに済みます。

</details>

[← 05 Flink でリアルタイム集計](05-flink-window.md) ｜ [目次](../README.md) ｜ [次へ：07 SQL で分析・可視化 →](07-analyze-visualize.md)
