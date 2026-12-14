-- 時間帯ごとの PV（平日と週末を比べる）
SELECT
  substr(ts, 12, 2)                                         AS hour,
  count_if(day_of_week(CAST(dt AS date)) <= 5)              AS weekday_pv,   -- 1=月 … 5=金
  count_if(day_of_week(CAST(dt AS date)) >= 6)              AS weekend_pv,   -- 6=土, 7=日
  round(avg(response_ms))                                   AS avg_response_ms
FROM access_logs_parquet
WHERE page_type <> 'api'
  AND device <> 'bot'
GROUP BY substr(ts, 12, 2)
ORDER BY hour;
