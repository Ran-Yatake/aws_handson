-- ============================================================
-- 05 分析クエリ（07 章）
--   結果の右上の「Chart」を押すと、そのままグラフにできる（クエリエディタ v2）
-- ============================================================

-- ------------------------------------------------------------
-- (A) DAU（1 日に遊んだ人数）と新規プレイヤー数の推移        → 折れ線グラフ
-- ------------------------------------------------------------
SELECT
    d.full_date,
    COUNT(DISTINCT f.player_id)                                    AS dau,
    COUNT(DISTINCT CASE WHEN p.first_login_date = d.full_date THEN f.player_id END) AS new_players
FROM game.fact_events f
JOIN game.dim_date   d ON f.date_key  = d.date_key
JOIN game.dim_player p ON f.player_id = p.player_id
WHERE f.event_type = 'login'
GROUP BY d.full_date
ORDER BY d.full_date;

-- ------------------------------------------------------------
-- (B) コホート別リテンション率（D1 / D3 / D7）               → 表 / 棒グラフ
--     コホート = 「同じ日に始めたプレイヤーのグループ」
--     D1 = 始めた日の翌日にもログインした人の割合
-- ------------------------------------------------------------
WITH logins AS (
    SELECT DISTINCT f.player_id, d.full_date AS play_date
    FROM game.fact_events f
    JOIN game.dim_date d ON f.date_key = d.date_key
    WHERE f.event_type = 'login'
),
last_day AS (
    SELECT MAX(play_date) AS max_date FROM logins
)
SELECT
    p.first_login_date                                         AS cohort,
    COUNT(DISTINCT p.player_id)                                AS players,
    ROUND(100.0 * COUNT(DISTINCT CASE WHEN l.play_date = p.first_login_date + 1 THEN p.player_id END)
          / COUNT(DISTINCT p.player_id), 1)                    AS d1_pct,
    ROUND(100.0 * COUNT(DISTINCT CASE WHEN l.play_date = p.first_login_date + 3 THEN p.player_id END)
          / COUNT(DISTINCT p.player_id), 1)                    AS d3_pct,
    ROUND(100.0 * COUNT(DISTINCT CASE WHEN l.play_date = p.first_login_date + 7 THEN p.player_id END)
          / COUNT(DISTINCT p.player_id), 1)                    AS d7_pct
FROM game.dim_player p
JOIN logins l ON p.player_id = l.player_id
CROSS JOIN last_day
WHERE p.first_login_date <= last_day.max_date - 7   -- 7 日後まで観測できたコホートだけ
GROUP BY p.first_login_date
ORDER BY p.first_login_date;

-- ------------------------------------------------------------
-- (C) リテンションカーブ（始めてから N 日後に遊んだ人の割合）  → 折れ線グラフ
-- ------------------------------------------------------------
WITH logins AS (
    SELECT DISTINCT f.player_id, d.full_date AS play_date
    FROM game.fact_events f
    JOIN game.dim_date d ON f.date_key = d.date_key
    WHERE f.event_type = 'login'
),
max_date AS (SELECT MAX(play_date) AS d FROM logins),
eligible AS (   -- 14 日後まで観測できていなくても、N 日後を観測できた人だけを分母にする
    SELECT p.player_id, p.first_login_date, m.d - p.first_login_date AS observable_days
    FROM game.dim_player p CROSS JOIN max_date m
),
days AS (
    SELECT DISTINCT l.play_date - e.first_login_date AS day_n
    FROM logins l JOIN eligible e USING (player_id)
)
SELECT
    days.day_n,
    ROUND(100.0 * COUNT(DISTINCT CASE WHEN l.play_date - e.first_login_date = days.day_n THEN e.player_id END)
          / NULLIF(COUNT(DISTINCT CASE WHEN e.observable_days >= days.day_n THEN e.player_id END), 0), 1) AS retention_pct
FROM days
CROSS JOIN eligible e
LEFT JOIN logins l ON l.player_id = e.player_id
WHERE days.day_n BETWEEN 0 AND 13
GROUP BY days.day_n
ORDER BY days.day_n;

-- ------------------------------------------------------------
-- (D) 離脱ポイント①: 離脱したプレイヤーが「最後に倒されたエリア」 → 棒グラフ
--     離脱 = 最後のログインから 3 日以上ログインしていない
-- ------------------------------------------------------------
WITH churned AS (
    SELECT player_id
    FROM game.dim_player
    WHERE last_login_date <= (SELECT MAX(full_date) FROM game.dim_date) - 3
),
last_death AS (
    SELECT f.player_id, f.area_id,
           ROW_NUMBER() OVER (PARTITION BY f.player_id ORDER BY f.event_ts DESC) AS rn
    FROM game.fact_events f
    JOIN churned c ON f.player_id = c.player_id
    WHERE f.event_type = 'death'
)
SELECT a.area_id, a.area_name, a.recommended_level, COUNT(*) AS churned_players
FROM last_death ld
JOIN game.dim_area a ON ld.area_id = a.area_id
WHERE ld.rn = 1
GROUP BY a.area_id, a.area_name, a.recommended_level
ORDER BY churned_players DESC;

-- ------------------------------------------------------------
-- (E) 離脱ポイント②: 最高レベル別に見た「離脱した人」と「続けている人」 → 積み上げ棒グラフ
-- ------------------------------------------------------------
SELECT
    max_level,
    SUM(CASE WHEN last_login_date <= (SELECT MAX(full_date) FROM game.dim_date) - 3 THEN 1 ELSE 0 END) AS churned,
    SUM(CASE WHEN last_login_date >  (SELECT MAX(full_date) FROM game.dim_date) - 3 THEN 1 ELSE 0 END) AS active
FROM game.dim_player
GROUP BY max_level
ORDER BY max_level;

-- ------------------------------------------------------------
-- (F) エリアごとの死亡数と「1 人あたりの死亡回数」             → 棒グラフ / ヒートマップ
-- ------------------------------------------------------------
SELECT
    a.grid_row, a.grid_col, a.area_id, a.area_name,
    COUNT(*)                                        AS deaths,
    COUNT(DISTINCT f.player_id)                     AS players,
    ROUND(COUNT(*)::FLOAT / COUNT(DISTINCT f.player_id), 2) AS deaths_per_player
FROM game.fact_events f
JOIN game.dim_area a ON f.area_id = a.area_id
WHERE f.event_type = 'death'
GROUP BY a.grid_row, a.grid_col, a.area_id, a.area_name
ORDER BY deaths DESC;

-- ------------------------------------------------------------
-- (G) 課金: アイテム別の売上と、課金した人・しない人の継続日数   → 円グラフ / 表
-- ------------------------------------------------------------
SELECT item, COUNT(*) AS purchases, SUM(amount) AS revenue_yen
FROM game.fact_events
WHERE event_type = 'purchase'
GROUP BY item
ORDER BY revenue_yen DESC;

SELECT
    CASE WHEN is_payer THEN '課金あり' ELSE '課金なし' END AS payer,
    COUNT(*)                                             AS players,
    ROUND(AVG(last_login_date - first_login_date + 1.0), 1) AS avg_days_played,
    ROUND(AVG(max_level::FLOAT), 1)                       AS avg_max_level
FROM game.dim_player
GROUP BY 1;
