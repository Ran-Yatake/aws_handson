-- 流入元ごとのセッション数（セッションの最初のページのリファラで判定）
WITH first_hit AS (
  SELECT
    session_id,
    min_by(referrer, ts) AS first_referrer
  FROM access_logs_parquet
  WHERE device <> 'bot'
  GROUP BY session_id
)
SELECT
  CASE WHEN first_referrer IS NULL OR first_referrer = '' THEN '(direct)'
       ELSE url_extract_host(first_referrer) END AS referrer_host,
  count(*) AS sessions
FROM first_hit
GROUP BY 1
ORDER BY sessions DESC;
