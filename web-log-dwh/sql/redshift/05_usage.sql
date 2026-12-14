-- 直近のクエリの実行時間（ミリ秒）を確認する
SELECT query_id,
       LEFT(query_text, 60)           AS query,
       elapsed_time / 1000            AS elapsed_ms,
       returned_rows,
       status
FROM sys_query_history
WHERE user_id > 1                     -- システムのクエリを除く
  AND query_type = 'SELECT'
ORDER BY start_time DESC
LIMIT 20;

-- 課金の対象になった RPU 時間（1 分ごと）
-- charged_seconds = その 1 分間に課金された「RPU × 秒」
SELECT start_time, end_time, compute_capacity, charged_seconds
FROM sys_serverless_usage
WHERE charged_seconds > 0
ORDER BY start_time DESC
LIMIT 30;

-- 今日の合計 RPU 時間（この値 × RPU 時間あたりの単価 ≒ 今日の計算の料金）
SELECT ROUND(SUM(charged_seconds) / 3600.0, 3) AS rpu_hours_today
FROM sys_serverless_usage
WHERE start_time >= TRUNC(GETDATE());
