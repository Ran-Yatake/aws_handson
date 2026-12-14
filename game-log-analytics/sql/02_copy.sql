-- ============================================================
-- 02 S3 の生ログを COPY で読み込む（06 章）
--   game-log-lake-123456789012 の部分を、自分のバケット名（cdk deploy の出力 LakeBucketName）に置き換える
-- ============================================================

-- COPY は「追記」なので、やり直すときは先に空にする（同じイベントが 2 重に入らないように）
TRUNCATE game.stg_events;

-- raw/ の下にあるファイル（過去データ + Firehose が書いたファイル）をまとめて読み込む
COPY game.stg_events
FROM 's3://game-log-lake-123456789012/raw/'
IAM_ROLE default          -- CDK で名前空間に設定した「デフォルトの IAM ロール」を使う
FORMAT AS JSON 'auto'     -- JSON のキーと同じ名前の列に入れる
REGION 'ap-northeast-1';

-- 読み込めた件数
SELECT COUNT(*) FROM game.stg_events;

-- 種類ごとの件数
SELECT event_type, COUNT(*) AS cnt
FROM game.stg_events
GROUP BY event_type
ORDER BY cnt DESC;

-- うまく読み込めなかった行があるときは、ここに理由が出る
SELECT query_id, file_name, line_number, column_name, error_message
FROM sys_load_error_detail
ORDER BY start_time DESC
LIMIT 10;
