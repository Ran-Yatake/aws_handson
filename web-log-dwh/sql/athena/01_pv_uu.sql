-- 日別の PV・UU・セッション数
-- PV = 表示されたページの数、UU = 訪れた人（ブラウザ）の数、セッション = 訪問の回数
SELECT
  dt,
  count(*)                   AS pv,
  count(DISTINCT visitor_id) AS uu,
  count(DISTINCT session_id) AS sessions
FROM access_logs_parquet
WHERE page_type <> 'api'   -- カート追加などの API 呼び出しはページではない
  AND device <> 'bot'      -- 検索エンジンなどのボットは数えない
  AND status = 200
GROUP BY dt
ORDER BY dt;
