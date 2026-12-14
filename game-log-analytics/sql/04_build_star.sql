-- ============================================================
-- 04 ステージングからスタースキーマを作る（06 章）
--   何度実行しても同じ結果になるように、最初に中身を空にしてから入れ直す
-- ============================================================

-- ------------------------------------------------------------
-- (1) ファクト: 時刻を日本時間に直し、日付キーを付ける
--     ts（UNIX 時間・ミリ秒）→ TIMESTAMP（UTC）→ 日本時間
-- ------------------------------------------------------------
TRUNCATE game.fact_events;
INSERT INTO game.fact_events
SELECT
    event_id,
    event_ts,
    CAST(TO_CHAR(event_ts, 'YYYYMMDD') AS INTEGER) AS date_key,
    player_id,
    area_id,
    session_id,
    event_type,
    level,
    target,
    item,
    amount
FROM (
    SELECT
        s.*,
        CONVERT_TIMEZONE('UTC', 'Asia/Tokyo', TIMESTAMP 'epoch' + s.ts / 1000.0 * INTERVAL '1 second') AS event_ts,
        -- 同じ event_id が 2 回入っていたら 1 件だけ残す（送信の再試行などで重複することがある）
        ROW_NUMBER() OVER (PARTITION BY s.event_id ORDER BY s.ts) AS rn
    FROM game.stg_events s
) t
WHERE rn = 1;

-- ------------------------------------------------------------
-- (2) ディメンション: 日付（ファクトに出てくる日付だけ）
-- ------------------------------------------------------------
TRUNCATE game.dim_date;
INSERT INTO game.dim_date
SELECT DISTINCT
    date_key,
    TRUNC(event_ts) AS full_date,
    CASE DATE_PART(dow, event_ts)
        WHEN 0 THEN '日' WHEN 1 THEN '月' WHEN 2 THEN '火' WHEN 3 THEN '水'
        WHEN 4 THEN '木' WHEN 5 THEN '金' ELSE '土'
    END AS day_of_week,
    DATE_PART(dow, event_ts) IN (0, 6) AS is_weekend
FROM game.fact_events;

-- ------------------------------------------------------------
-- (3) ディメンション: プレイヤー（イベントから集計して作る）
-- ------------------------------------------------------------
TRUNCATE game.dim_player;
INSERT INTO game.dim_player
SELECT
    player_id,
    MAX(platform)                                              AS platform,
    MIN(CASE WHEN event_type = 'login' THEN TRUNC(event_ts) END) AS first_login_date,
    MAX(CASE WHEN event_type = 'login' THEN TRUNC(event_ts) END) AS last_login_date,
    MAX(level)                                                 AS max_level,
    COALESCE(SUM(amount), 0)                                   AS total_spent,
    COALESCE(SUM(amount), 0) > 0                               AS is_payer
FROM (
    SELECT f.*, s.platform
    FROM game.fact_events f
    JOIN (SELECT DISTINCT player_id, platform FROM game.stg_events) s USING (player_id)
) e
GROUP BY player_id;

-- ------------------------------------------------------------
-- (4) 確認: 件数とスタースキーマの JOIN
-- ------------------------------------------------------------
SELECT 'fact_events' AS table_name, COUNT(*) FROM game.fact_events
UNION ALL SELECT 'dim_player', COUNT(*) FROM game.dim_player
UNION ALL SELECT 'dim_date',   COUNT(*) FROM game.dim_date
UNION ALL SELECT 'dim_area',   COUNT(*) FROM game.dim_area;

-- ファクトを 3 つのディメンションと JOIN して「曜日 × エリアの種類ごとの死亡数」を出す
SELECT d.day_of_week, a.area_type, COUNT(*) AS deaths
FROM game.fact_events f
JOIN game.dim_date   d ON f.date_key  = d.date_key
JOIN game.dim_area   a ON f.area_id   = a.area_id
JOIN game.dim_player p ON f.player_id = p.player_id
WHERE f.event_type = 'death'
GROUP BY d.day_of_week, a.area_type
ORDER BY d.day_of_week, deaths DESC;
