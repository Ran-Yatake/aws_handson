-- 比較用のクエリ（Athena の 01・03・05 と同じ内容を Redshift の SQL で書いたもの）
-- 公平に比べるため、結果のキャッシュを切っておく
SET enable_result_cache_for_session TO off;

-- Q1: 日別の PV・UU（Redshift の中のテーブル）
SELECT LEFT(ts, 10) AS dt, count(*) AS pv, count(DISTINCT visitor_id) AS uu
FROM access_logs
WHERE page_type <> 'api' AND device <> 'bot' AND status = 200
GROUP BY 1 ORDER BY 1;

-- Q1': 同じ集計を Spectrum（S3 の Parquet を直接読む）で
SELECT dt, count(*) AS pv, count(DISTINCT visitor_id) AS uu
FROM weblog_lake.access_logs_parquet
WHERE page_type <> 'api' AND device <> 'bot' AND status = 200
GROUP BY 1 ORDER BY 1;

-- Q2: 1 時間ごとの 5xx エラー率 ワースト 20
SELECT LEFT(ts, 10) AS dt, SUBSTRING(ts, 12, 2) AS hour,
       count(*) AS requests,
       SUM(CASE WHEN status >= 500 THEN 1 ELSE 0 END) AS errors_5xx,
       ROUND(100.0 * SUM(CASE WHEN status >= 500 THEN 1 ELSE 0 END) / count(*), 2) AS error_rate_pct
FROM access_logs
GROUP BY 1, 2
HAVING SUM(CASE WHEN status >= 500 THEN 1 ELSE 0 END) > 0
ORDER BY error_rate_pct DESC
LIMIT 20;

-- Q3: 購入までのファネル
WITH s AS (
  SELECT session_id,
         MAX(CASE WHEN page_type = 'product'  THEN 1 ELSE 0 END) AS product,
         MAX(CASE WHEN page_type = 'cart'     THEN 1 ELSE 0 END) AS cart,
         MAX(CASE WHEN page_type = 'checkout' THEN 1 ELSE 0 END) AS checkout,
         MAX(CASE WHEN page_type = 'complete' THEN 1 ELSE 0 END) AS complete
  FROM access_logs
  WHERE device <> 'bot' AND status = 200
  GROUP BY session_id
)
SELECT count(*) AS sessions, SUM(product) AS step1_product, SUM(cart) AS step2_cart,
       SUM(checkout) AS step3_checkout, SUM(complete) AS step4_complete,
       ROUND(100.0 * SUM(complete) / count(*), 2) AS cvr_pct
FROM s;

-- Q4: ソートキーが効く例（1 日だけに絞る）。<日付> はデータのある日付に置き換える
SELECT page_type, count(*) AS requests,
       APPROXIMATE PERCENTILE_DISC(0.95) WITHIN GROUP (ORDER BY response_ms) AS p95_ms
FROM access_logs
WHERE ts BETWEEN '<日付> 00:00:00' AND '<日付> 23:59:59'
GROUP BY page_type
ORDER BY p95_ms DESC;
