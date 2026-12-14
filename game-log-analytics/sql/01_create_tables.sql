-- ============================================================
-- 01 テーブルを作る（06 章）
--   Redshift クエリエディタ v2 で、上から順番に実行する
-- ============================================================

-- この教材用のスキーマ（テーブルを入れるフォルダのようなもの）
CREATE SCHEMA IF NOT EXISTS game;

-- ------------------------------------------------------------
-- (1) ステージングテーブル: S3 の JSON をそのままの形で読み込む「仮置き場」
--     列名は JSON のキーと同じにしておく（COPY の JSON 'auto' が名前で対応付ける）
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS game.stg_events (
    event_id    VARCHAR(32),
    event_type  VARCHAR(16),
    ts          BIGINT,          -- イベントの時刻（UNIX 時間・ミリ秒）
    event_time  VARCHAR(32),     -- 同じ時刻の文字列（UTC）
    player_id   VARCHAR(16),
    session_id  VARCHAR(16),
    platform    VARCHAR(16),
    area_id     VARCHAR(4),
    x           DOUBLE PRECISION,
    y           DOUBLE PRECISION,
    level       INTEGER,
    target      VARCHAR(64),     -- 倒した / 倒された相手（日本語は 1 文字 3 バイト）
    item        VARCHAR(64),     -- 課金アイテム
    amount      INTEGER          -- 課金額（円）
);

-- ------------------------------------------------------------
-- (2) スタースキーマ: 真ん中に「事実（ファクト）」、周りに「切り口（ディメンション）」
-- ------------------------------------------------------------

-- ディメンション: エリア（マップの 16 マス）
CREATE TABLE IF NOT EXISTS game.dim_area (
    area_id            VARCHAR(4) PRIMARY KEY,
    area_name          VARCHAR(64),
    area_type          VARCHAR(16),   -- town / field / dungeon
    recommended_level  INTEGER,
    grid_row           CHAR(1),       -- A〜D
    grid_col           INTEGER        -- 1〜4
);

-- ディメンション: 日付
CREATE TABLE IF NOT EXISTS game.dim_date (
    date_key     INTEGER PRIMARY KEY,  -- 20261208 のような数値
    full_date    DATE,
    day_of_week  VARCHAR(4),           -- 月〜日
    is_weekend   BOOLEAN
);

-- ディメンション: プレイヤー
CREATE TABLE IF NOT EXISTS game.dim_player (
    player_id         VARCHAR(16) PRIMARY KEY,
    platform          VARCHAR(16),
    first_login_date  DATE,       -- 初めて遊んだ日（コホート = 同期生のグループ分けに使う）
    last_login_date   DATE,
    max_level         INTEGER,
    total_spent       INTEGER,    -- 課金の合計（円）
    is_payer          BOOLEAN
);

-- ファクト: 1 行 = 1 イベント
CREATE TABLE IF NOT EXISTS game.fact_events (
    event_id    VARCHAR(32),
    event_ts    TIMESTAMP,        -- 日本時間
    date_key    INTEGER,          -- → dim_date
    player_id   VARCHAR(16),      -- → dim_player
    area_id     VARCHAR(4),       -- → dim_area
    session_id  VARCHAR(16),
    event_type  VARCHAR(16),
    level       INTEGER,
    target      VARCHAR(64),
    item        VARCHAR(64),
    amount      INTEGER
)
SORTKEY (event_ts);             -- 期間で絞り込むクエリが速くなる

-- ------------------------------------------------------------
-- (3) エリアのマスターデータ（ゲームの設定なので、手で登録する）
-- ------------------------------------------------------------
TRUNCATE game.dim_area;
INSERT INTO game.dim_area VALUES
    ('A1', 'はじまりの村', 'town',    1,  'A', 1),
    ('A2', '風の草原',     'field',   1,  'A', 2),
    ('A3', '水晶の湖',     'field',   3,  'A', 3),
    ('A4', '北の見張り塔', 'dungeon', 6,  'A', 4),
    ('B1', '霧の森',       'field',   2,  'B', 1),
    ('B2', '旅人の宿場',   'town',    1,  'B', 2),
    ('B3', '古代遺跡',     'dungeon', 5,  'B', 3),
    ('B4', '氷の洞窟',     'dungeon', 8,  'B', 4),
    ('C1', '毒の沼地',     'field',   4,  'C', 1),
    ('C2', '交易都市',     'town',    1,  'C', 2),
    ('C3', '灼熱の砂漠',   'field',   7,  'C', 3),
    ('C4', '雷の峡谷',     'dungeon', 11, 'C', 4),
    ('D1', '海賊の入り江', 'field',   6,  'D', 1),
    ('D2', '黒曜の鉱山',   'dungeon', 9,  'D', 2),
    ('D3', '竜の谷',       'dungeon', 10, 'D', 3),
    ('D4', '魔王の城',     'dungeon', 15, 'D', 4);

SELECT * FROM game.dim_area ORDER BY area_id;
