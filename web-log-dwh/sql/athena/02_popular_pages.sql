-- 人気の商品ページ TOP 20
SELECT
  path,
  count(*)                   AS pv,
  count(DISTINCT visitor_id) AS uu
FROM access_logs_parquet
WHERE page_type = 'product'
  AND device <> 'bot'
  AND status = 200
GROUP BY path
ORDER BY pv DESC
LIMIT 20;
