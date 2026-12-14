-- ============================================================
-- 03 Redshift Spectrum: S3 のファイルを「読み込まずに」そのまま SQL で読む（06 章）
-- ============================================================

-- CDK で作った Glue データカタログのデータベース game_log_raw を、外部スキーマ spectrum として使う
CREATE EXTERNAL SCHEMA IF NOT EXISTS spectrum
FROM DATA CATALOG
DATABASE 'game_log_raw'
IAM_ROLE default;

-- 外部テーブルの定義を確認する（列とパーティション）
SELECT schemaname, tablename, location
FROM svv_external_tables
WHERE schemaname = 'spectrum';

-- ------------------------------------------------------------
-- パーティション（dt=日付 のフォルダ）を登録する
--   1 日分だけ手で登録してみる。日付とバケット名は自分の環境に合わせる
--   （全部の日付をまとめて登録するには tools/add_partitions.py を使う）
-- ------------------------------------------------------------
ALTER TABLE spectrum.raw_events
ADD IF NOT EXISTS PARTITION (dt = '2026-12-08')
LOCATION 's3://game-log-lake-123456789012/raw/dt=2026-12-08/';

-- 登録されたパーティション
SELECT values, location
FROM svv_external_partitions
WHERE schemaname = 'spectrum' AND tablename = 'raw_events'
ORDER BY values;

-- ------------------------------------------------------------
-- S3 のファイルに直接 SQL を投げる
-- ------------------------------------------------------------

-- 日付ごと・種類ごとの件数（WHERE dt = ... で読むフォルダを絞ると、読むデータ量 = 料金が減る）
SELECT dt, event_type, COUNT(*) AS cnt
FROM spectrum.raw_events
WHERE dt >= '2026-12-01'
GROUP BY dt, event_type
ORDER BY dt, cnt DESC;

-- 今日のデータ（Firehose が数分前に書いたファイル）も、COPY し直さずに見える
SELECT area_id, COUNT(*) AS deaths
FROM spectrum.raw_events
WHERE dt = '2026-12-08' AND event_type = 'death'
GROUP BY area_id
ORDER BY deaths DESC;

-- Spectrum のクエリがどれだけ S3 を読んだか（料金の目安）
SELECT query_id, TRIM(table_name) AS table_name, total_partitions, qualified_partitions,
       scanned_files, returned_rows, ROUND(returned_bytes / 1024.0 / 1024.0, 2) AS scanned_mb
FROM sys_external_query_detail
ORDER BY start_time DESC
LIMIT 10;
