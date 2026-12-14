# 05 Glue と Athena でログを分析しよう

[← 04 ログを集める](04-ingest.md) ｜ [目次](../README.md) ｜ [次へ：06 JSON と Parquet →](06-format-compare.md)

## この章のゴール

- **Glue Crawler** で、S3 のファイルからテーブルとパーティションを作れる
- Athena の **ワークグループ** を切り替えて、クエリを実行できる
- **PV・UU、人気ページ、エラー率、時間帯別、ファネル** を SQL で集計できる
- データから **障害が起きた日時** を見つけられる

---

## 1. Glue Crawler を実行する

![Glue Crawler とデータカタログ](../images/glue-crawler.svg)

S3 にファイルを置いただけでは、Athena は「どこに、どんな列のデータがあるのか」を知りません。その情報を **Glue Data Catalog**（目録）に登録するのが **Glue Crawler**（調査員）です。

Crawler は次のことを自動で行います。

1. 指定されたフォルダ（`parquet/` と `json/`）の **ファイルを読んで**、形式（Parquet か JSON か）と **列の名前・型** を推定する
2. フォルダごとに **テーブル** を作る（`access_logs_parquet`、`access_logs_json`）
3. `dt=2026-12-01/` のようなフォルダを見つけて、**パーティション** として登録する

### コンソールで実行する

1. **AWS Glue** → 左のメニューの **Data Catalog** → **クローラー (Crawlers)** を開きます。
2. `weblog-dwh-crawler` を選んで、**実行 (Run)** をクリックします。
3. 状態が **Running → Stopping → Ready** と変わるまで待ちます（**1〜3 分**）。
4. 下の **クローラーの実行 (Crawler runs)** で、**テーブルの変更 (Table changes)** が「2 created」、**パーティションの変更** が「14 created」〜「16 created」程度になっていれば成功です。

CLI で実行することもできます。

```bash
aws glue start-crawler --name weblog-dwh-crawler
aws glue get-crawler --name weblog-dwh-crawler --query "Crawler.State"
```

> [!WARNING]
> Crawler は、**1 回実行するごとに最低 10 分ぶんの料金（DPU 時間）** がかかります。必要なとき以外は実行しないようにしましょう。新しいパーティションを追加するだけなら、この章の「6.」で紹介する `MSCK REPAIR TABLE` などの方法もあります。

## 2. できたテーブルを確認する

**AWS Glue** → **Data Catalog** → **データベース** → `weblog_db` を開くと、3 つのテーブルが表示されます。

| テーブル | 中身 |
|---|---|
| `firehose_schema` | CDK で作った、Firehose の変換用の設計図（データなし） |
| `access_logs_parquet` | Crawler が作った、`parquet/` のテーブル（分類：**parquet**） |
| `access_logs_json` | Crawler が作った、`json/` のテーブル（分類：**json**） |

`access_logs_parquet` を開いて、次を確認しましょう。

- **スキーマ**：`ts`、`visitor_id`、…、`source` の 15 列と、最後に **パーティションキー** の `dt`
- **パーティション** タブ：`2026-12-01` 〜 の日付が並んでいる
- **場所 (Location)**：`s3://weblog-dwh-data-…/parquet/`

> [!NOTE]
> Glue Data Catalog のテーブルは、データそのものではなく「**どこに、どんな形のデータがあるか**」の情報だけを持っています。テーブルを削除しても、S3 のファイルは消えません。

## 3. Athena の準備

1. **Amazon Athena** → **クエリエディタ** を開きます（初めての場合は「データをクエリする」などのボタンから開きます）。
2. 右上の **ワークグループ** を、`primary` から **`weblog-dwh-wg`** に切り替えます。確認のダイアログが出たら **承認** します。
3. 左側の **データソース** が `AwsDataCatalog`、**データベース** が `weblog_db` になっていることを確認します。

> [!IMPORTANT]
> ワークグループを切り替えないと、「クエリ結果の保存先が設定されていません」というエラーになります。`weblog-dwh-wg` には、結果の保存先（`weblog-dwh-athena-results-…`）と **1 クエリ 1 GB までのスキャン上限** が設定されています。

## 4. 最初のクエリ

クエリエディタに次の SQL を入力して、**実行 (Run)** をクリックします。

```sql
SELECT * FROM access_logs_parquet LIMIT 10;
```

10 行のログが表示されたら成功です。結果の上に表示される **実行時間 (Run time)** と **スキャンしたデータ (Data scanned)** にも注目しましょう。この 2 つが、Athena の **速さ** と **料金** を表しています。

件数も数えてみましょう。

```sql
SELECT dt, count(*) AS rows FROM access_logs_parquet GROUP BY dt ORDER BY dt;
```

04 章で送った行数と、だいたい同じになっていれば OK です。

## 5. 保存済みクエリで分析しよう

CDK が、`sql/athena/` の SQL を **保存済みクエリ (Saved queries)** として登録しています。クエリエディタの上の **保存したクエリ** タブから、名前をクリックすると呼び出せます。

> [!TIP]
> 以下の「結果の例」は、2026-12-08 に生成したデータでの値です。生成した日によって日付や数字は少し変わりますが、**傾向** は同じになるはずです。

### 01 日別の PV・UU・セッション数

```sql
SELECT dt,
       count(*)                   AS pv,
       count(DISTINCT visitor_id) AS uu,
       count(DISTINCT session_id) AS sessions
FROM access_logs_parquet
WHERE page_type <> 'api' AND device <> 'bot' AND status = 200
GROUP BY dt
ORDER BY dt;
```

| 用語 | 意味 |
|---|---|
| **PV（ページビュー）** | ページが表示された回数 |
| **UU（ユニークユーザー / ユニークビジター）** | 訪れた人（ブラウザ）の数。同じ人が何回来ても 1 |
| **セッション** | 訪問の回数。同じ人が朝と夜に来たら 2 |

`WHERE` で、**ページではないもの**（カート追加の API）、**ボット**、**エラーのページ** を除いているのがポイントです。何を数えるのかを決めるのが、ログ分析の第一歩です。

結果の例：`2026-12-05`（土）と `2026-12-06`（日）は、平日より PV が **約 1.4 倍** 多くなっています。

### 02 人気の商品ページ TOP 20

上位の数商品に PV が集中している（いわゆる **ロングテール**）ことが分かります。

### 03 1 時間ごとのサーバーエラー率（5xx）

```sql
SELECT dt, substr(ts, 12, 2) AS hour,
       count(*)                                             AS requests,
       count_if(status >= 500)                              AS errors_5xx,
       round(100.0 * count_if(status >= 500) / count(*), 2) AS error_rate_pct
FROM access_logs_parquet
GROUP BY dt, substr(ts, 12, 2)
HAVING count_if(status >= 500) > 0
ORDER BY error_rate_pct DESC
LIMIT 20;
```

- `substr(ts, 12, 2)`：`2026-12-05 20:14:03` の 12 文字目から 2 文字 = **時** を取り出します。
- `count_if(条件)`：条件に合う行だけを数える、Athena（Trino）の関数です。
- `HAVING`：`GROUP BY` で集計した **後の** 結果を絞り込みます（`WHERE` は集計の **前**）。

### 🔍 ミッション：障害はいつ、どこで起きた？

03 の結果の 1 行目を見ると、**ある日の 20 時台だけ、エラー率が飛び抜けて高い** はずです。その時間に、**どのページで、どんなエラーが出ていたか** を調べてみましょう。

```sql
SELECT page_type, status, count(*) AS n, round(avg(response_ms)) AS avg_ms
FROM access_logs_parquet
WHERE dt = '2026-12-05'              -- 03 で見つけた日付に置き換える
  AND substr(ts, 12, 2) = '20'
  AND status >= 500
GROUP BY page_type, status
ORDER BY n DESC;
```

結果の例：`api`（カート追加・注文）、`checkout`、`complete` で **503**（Service Unavailable）が集中し、応答時間も通常の数倍になっています。**購入手続きのシステムに障害が起きていた** と推測できます。

> [!TIP]
> 現場では、このようにログから「いつ・どこで・何が」起きたかを絞り込んで、障害の原因調査や、影響を受けたお客さまの数の把握を行います。障害の時間帯に **購入完了 (`complete`) の数がどれだけ減ったか** も調べてみましょう。

### 04 時間帯ごとの PV（平日と週末）

昼休みの **12 時台** と、夜の **20〜22 時台** に山があり、深夜 3〜5 時は少ない…という 1 日のリズムが見えます。グラフにすると分かりやすいので、結果の右上の **ダウンロード** から CSV を保存して、表計算ソフトで折れ線グラフにしてみましょう。

### 05 購入までのファネル

![購入までのファネル](../images/funnel.svg)

```sql
WITH s AS (
  SELECT session_id,
         max(IF(page_type = 'product',  1, 0)) AS product,
         max(IF(page_type = 'cart',     1, 0)) AS cart,
         max(IF(page_type = 'checkout', 1, 0)) AS checkout,
         max(IF(page_type = 'complete', 1, 0)) AS complete
  FROM access_logs_parquet
  WHERE device <> 'bot' AND status = 200
  GROUP BY session_id
)
SELECT count(*) AS sessions, sum(product) AS step1_product, sum(cart) AS step2_cart,
       sum(checkout) AS step3_checkout, sum(complete) AS step4_complete,
       round(100.0 * sum(complete) / count(*), 2) AS cvr_pct
FROM s;
```

- **ファネル（漏斗）**：購入までの段階ごとに、何人が残っているかを表したものです。段階が進むほど人が減るので、漏斗の形になります。
- `WITH s AS (…)`：**共通テーブル式 (CTE)**。まず「セッションごとに、各段階のページを見たか（1 / 0）」の表を作り、それを集計しています。
- **CVR（コンバージョン率）**：訪問のうち、購入まで至った割合です。

結果の例：約 14.8 万セッションのうち、商品ページまで進むのは約 63%、カートは約 12%、購入完了は **約 5%** です。どの段階で一番多くの人が離れているかが、サイトの改善のヒントになります。

> [!NOTE]
> このクエリは「その段階のページを 1 回でも見たか」を数えているだけで、**順番** は見ていません。厳密なファネルを作るには、ページを見た時刻の順番も確認する必要があります（09 章の発展課題）。

### 06 流入元ごとのセッション数

`min_by(referrer, ts)` は、「`ts` が一番小さい（＝ 最初の）行の `referrer`」を返す関数です。セッションの **入口** のリファラで、どこから来たのかを判定しています。直接アクセス、検索エンジン、SNS、広告…の順に多いことが分かります。

### 07 ページの種類ごとの応答時間

`approx_percentile(response_ms, 0.95)` は **95 パーセンタイル**（遅い方から 5% の境目）を **近似値で** 計算する関数です。平均値は一部の極端に遅いアクセスに引っぱられるので、応答時間の分析では **中央値 (p50)** や **p95** をよく使います。検索 (`search`) と購入手続き (`checkout`) が遅いことが分かります。

## 6. 自分のアクセスを探そう

04 章で自作サイトにアクセスした記録を探してみましょう。

```sql
SELECT ts, method, path, status, device, ip
FROM access_logs_parquet
WHERE source = 'live'
ORDER BY ts DESC;
```

結果が 0 件の場合は、**今日のパーティションがまだ登録されていない** のかもしれません。Crawler をもう一度実行する代わりに、次の SQL でパーティションを追加できます。

```sql
MSCK REPAIR TABLE access_logs_parquet;
```

`MSCK REPAIR TABLE` は、テーブルの場所（`parquet/`）の下にある `dt=…` のフォルダを探して、**まだ登録されていないパーティションを追加** する命令です。

> [!NOTE]
> 新しいパーティションを Data Catalog に登録する方法は、ほかにもあります。
>
> | 方法 | 特徴 |
> |---|---|
> | Glue Crawler を再実行 | 列の追加なども検出できる。最低 10 分ぶんの料金 |
> | `MSCK REPAIR TABLE` | Hive 形式（`dt=…`）のフォルダを探して追加。フォルダが多いと遅い |
> | `ALTER TABLE … ADD PARTITION` | 追加するパーティションを指定する。速いが、毎回書く必要がある |
> | **パーティション射影** | 登録せずに、「`dt` は日付」というルールから Athena が計算する（09 章） |

---

## ✅ チェックリスト

- [ ] Glue Crawler を実行し、`access_logs_parquet` と `access_logs_json` ができた
- [ ] Athena のワークグループを `weblog-dwh-wg` に切り替えた
- [ ] 保存済みクエリ 01〜07 を実行し、結果を確認した
- [ ] 障害が起きた **日付・時間・ページ** を特定できた
- [ ] 自作サイトでの自分のアクセスを、Athena で見つけられた

## 💡 考えてみよう

1. 01 のクエリから `AND device <> 'bot'` を外すと、PV はどう変わるでしょうか？ ボットを除くのはなぜでしょうか？
2. 「スマートフォンと PC で、CVR（購入率）に違いはあるか」を調べる SQL を書いてみましょう。
3. 障害の時間帯（20 時台）に、**購入完了の数** は通常の土曜日の 20 時台と比べてどれくらい減ったでしょうか？

<details>
<summary>解答例</summary>

1. ボットのアクセスが加わるので、PV が増えます（商品ページが特に増えます）。ボットは人間のお客さまではないので、含めたままだと「人気の商品」や「サイトの利用状況」を見誤ります。

2. 05 のクエリに `device` を加えます。

```sql
WITH s AS (
  SELECT session_id, arbitrary(device) AS device,
         max(IF(page_type = 'complete', 1, 0)) AS complete
  FROM access_logs_parquet
  WHERE device <> 'bot' AND status = 200
  GROUP BY session_id
)
SELECT device, count(*) AS sessions, sum(complete) AS purchases,
       round(100.0 * sum(complete) / count(*), 2) AS cvr_pct
FROM s
GROUP BY device
ORDER BY sessions DESC;
```

`arbitrary(device)` は「グループの中のどれか 1 つの値」を返す関数です（1 つのセッションの `device` はすべて同じなので、どれでもかまいません）。

3. 次のように、日付ごとの 20 時台の購入完了数を比べます。結果の例では、翌日（日曜日）の 20 時台が約 100 件なのに対し、障害の日（土曜日）は約 40 件と、**半分以下** に減っています。エラーで購入をあきらめた人がいたためです。

```sql
SELECT dt, count(*) AS purchases
FROM access_logs_parquet
WHERE page_type = 'complete' AND status = 200 AND substr(ts, 12, 2) = '20'
GROUP BY dt
ORDER BY dt;
```

</details>

[← 04 ログを集める](04-ingest.md) ｜ [目次](../README.md) ｜ [次へ：06 JSON と Parquet →](06-format-compare.md)
