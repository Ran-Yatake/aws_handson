-- 1 時間ごとのサーバーエラー率（5xx）ワースト 20
SELECT
  dt,
  substr(ts, 12, 2)                                       AS hour,
  count(*)                                                AS requests,
  count_if(status >= 500)                                 AS errors_5xx,
  round(100.0 * count_if(status >= 500) / count(*), 2)    AS error_rate_pct
FROM access_logs_parquet
GROUP BY dt, substr(ts, 12, 2)
HAVING count_if(status >= 500) > 0
ORDER BY error_rate_pct DESC
LIMIT 20;
