-- Redshift Spectrum: Glue Data Catalog のデータベースを「外部スキーマ」として登録する
-- データは S3 に置いたまま、Redshift から SQL で読める
CREATE EXTERNAL SCHEMA IF NOT EXISTS weblog_lake
FROM DATA CATALOG
DATABASE 'weblog_db'
IAM_ROLE default;

-- 外部テーブル（Crawler が作ったテーブル）の一覧
SELECT schemaname, tablename, location
FROM svv_external_tables
WHERE schemaname = 'weblog_lake';

-- S3 の Parquet を直接読む
SELECT dt, count(*) FROM weblog_lake.access_logs_parquet GROUP BY dt ORDER BY dt;
