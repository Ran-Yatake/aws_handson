-- Redshift の中に、アクセスログ用のテーブルを作る
-- 列の順番は Parquet ファイル（Firehose のスキーマ）と同じにする
CREATE TABLE IF NOT EXISTS access_logs (
  ts           VARCHAR(19),     -- '2026-12-01 21:15:03'（日本時間）
  visitor_id   VARCHAR(64),
  session_id   VARCHAR(64),
  user_id      VARCHAR(32),
  method       VARCHAR(8),
  path         VARCHAR(512),
  page_type    VARCHAR(16),
  status       INTEGER,
  bytes        INTEGER,
  response_ms  INTEGER,
  referrer     VARCHAR(1024),
  user_agent   VARCHAR(1024),
  device       VARCHAR(16),
  ip           VARCHAR(45),
  source       VARCHAR(16)
)
DISTSTYLE AUTO      -- データの配り方は Redshift におまかせ
SORTKEY (ts);       -- 日時の順に並べて保存する（期間で絞り込むクエリが速くなる）
