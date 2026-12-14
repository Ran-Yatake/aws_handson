-- S3 の Parquet ファイルを、Redshift のテーブルに取り込む（ロード）
-- <アカウントID> は自分の 12 桁のアカウント ID に置き換える
COPY access_logs
FROM 's3://weblog-dwh-data-<アカウントID>/parquet/'
IAM_ROLE default
FORMAT AS PARQUET;

-- 取り込んだ件数を確認する
SELECT count(*) FROM access_logs;

-- 取り込みのエラーを確認する（何も表示されなければ OK）
SELECT * FROM sys_load_error_detail ORDER BY start_time DESC LIMIT 10;
