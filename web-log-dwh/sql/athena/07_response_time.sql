-- ページの種類ごとの応答時間（中央値・95 パーセンタイル）
SELECT
  page_type,
  count(*)                              AS requests,
  approx_percentile(response_ms, 0.5)   AS p50_ms,
  approx_percentile(response_ms, 0.95)  AS p95_ms,
  max(response_ms)                      AS max_ms
FROM access_logs_parquet
WHERE device <> 'bot'
GROUP BY page_type
ORDER BY p95_ms DESC;
