"""直近 1 分の「死亡多発エリア」をリアルタイムに集計する PyFlink アプリ。

Amazon Managed Service for Apache Flink（Flink 1.20）の上で動く。処理はすべて Flink SQL で書いている。

  入力: Kinesis ストリーム game-log-events（プレイログの JSON）
  出力: Kinesis ストリーム game-log-hot-areas（エリアごとの死亡数）

  (1) タンブリングウィンドウ: 1 分ごとに区切って数える（10:00〜10:01、10:01〜10:02 …）
  (2) スライディング（ホッピング）ウィンドウ: 幅 1 分の窓を 10 秒ずつずらして数える
"""

import json

from pyflink.table import EnvironmentSettings, TableEnvironment

# Managed Flink が、コンソール / CDK で設定した「ランタイムプロパティ」をこのファイルに書き出してくれる
APPLICATION_PROPERTIES_FILE = "/etc/flink/application_properties.json"


def load_properties():
    """ランタイムプロパティを {グループ名: {キー: 値}} の形で読み込む。"""
    with open(APPLICATION_PROPERTIES_FILE, encoding="utf-8") as f:
        groups = json.load(f)
    return {g["PropertyGroupId"]: g["PropertyMap"] for g in groups}


def main():
    props = load_properties()
    source = props["InputStream0"]
    sink = props["OutputStream0"]

    # ストリーミングモードで Table API / SQL の環境を作る
    t_env = TableEnvironment.create(EnvironmentSettings.in_streaming_mode())
    # ウィンドウの開始・終了時刻を日本時間で扱う
    t_env.get_config().set_local_timezone("Asia/Tokyo")

    # ------------------------------------------------------------
    # 1. 入力テーブル: Kinesis のプレイログ
    #    ts（ミリ秒）からイベント時刻を作り、5 秒までの遅れを待つ「ウォーターマーク」を設定する
    # ------------------------------------------------------------
    t_env.execute_sql(f"""
        CREATE TABLE game_events (
            event_type STRING,
            player_id  STRING,
            area_id    STRING,
            ts         BIGINT,
            event_time AS TO_TIMESTAMP_LTZ(ts, 3),
            WATERMARK FOR event_time AS event_time - INTERVAL '5' SECOND
        ) WITH (
            'connector' = 'kinesis',
            'stream.arn' = '{source["stream.arn"]}',
            'aws.region' = '{source["aws.region"]}',
            'source.init.position' = '{source.get("flink.source.init.position", "LATEST")}',
            'format' = 'json',
            'json.ignore-parse-errors' = 'true'
        )
    """)

    # ------------------------------------------------------------
    # 2. 出力テーブル: 集計結果を JSON で Kinesis に書き出す
    # ------------------------------------------------------------
    t_env.execute_sql(f"""
        CREATE TABLE hot_areas (
            window_type  STRING,
            window_start STRING,
            window_end   STRING,
            area_id      STRING,
            deaths       BIGINT,
            players      BIGINT
        ) WITH (
            'connector' = 'kinesis',
            'stream.arn' = '{sink["stream.arn"]}',
            'aws.region' = '{sink["aws.region"]}',
            'format' = 'json'
        )
    """)

    # ------------------------------------------------------------
    # 3. 死亡イベントだけを取り出したビュー
    # ------------------------------------------------------------
    t_env.execute_sql("""
        CREATE TEMPORARY VIEW deaths AS
        SELECT player_id, area_id, event_time
        FROM game_events
        WHERE event_type = 'death'
    """)

    # ------------------------------------------------------------
    # 4. ウィンドウ集計（2 つの INSERT を 1 つのジョブとしてまとめて実行する）
    # ------------------------------------------------------------
    statements = t_env.create_statement_set()

    # (1) タンブリングウィンドウ: 1 分ごと、重なりなし
    statements.add_insert_sql("""
        INSERT INTO hot_areas
        SELECT
            'TUMBLE',
            DATE_FORMAT(window_start, 'yyyy-MM-dd HH:mm:ss'),
            DATE_FORMAT(window_end,   'yyyy-MM-dd HH:mm:ss'),
            area_id,
            COUNT(*),
            COUNT(DISTINCT player_id)
        FROM TABLE(
            TUMBLE(TABLE deaths, DESCRIPTOR(event_time), INTERVAL '1' MINUTE)
        )
        GROUP BY window_start, window_end, area_id
    """)

    # (2) スライディング（ホッピング）ウィンドウ: 幅 1 分を 10 秒ずつずらす = 10 秒ごとに「直近 1 分」が出る
    statements.add_insert_sql("""
        INSERT INTO hot_areas
        SELECT
            'HOP',
            DATE_FORMAT(window_start, 'yyyy-MM-dd HH:mm:ss'),
            DATE_FORMAT(window_end,   'yyyy-MM-dd HH:mm:ss'),
            area_id,
            COUNT(*),
            COUNT(DISTINCT player_id)
        FROM TABLE(
            HOP(TABLE deaths, DESCRIPTOR(event_time), INTERVAL '10' SECOND, INTERVAL '1' MINUTE)
        )
        GROUP BY window_start, window_end, area_id
    """)

    # Managed Flink では、ジョブを登録したら main() はすぐに終わってよい（ジョブはクラスターで動き続ける）
    statements.execute()


if __name__ == "__main__":
    main()
