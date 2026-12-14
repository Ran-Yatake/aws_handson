"""疑似マーケットのティックを処理する PyFlink アプリ（Amazon Managed Service for Apache Flink 1.20 用）。

処理の流れ:
  1. Kinesis (ticks) からティックを読む                       … Flink SQL の CREATE TABLE
  2. 銘柄ごとに「前の価格」を状態として覚え、急騰・急落を検知する … DataStream API + キー付き状態
  3. 20 秒の幅・2 秒ずらしのスライディングウィンドウで移動平均を出す … Flink SQL の HOP ウィンドウ
  4. 結果を Kinesis (signals) に書き出す                      … Flink SQL の INSERT INTO

このファイルは S3 に置いた zip の中から実行される。手元の PC では動かさない。
"""

import json
import os
import time

from pyflink.common import Configuration, Row, Types
from pyflink.datastream import StreamExecutionEnvironment
from pyflink.datastream.functions import KeyedProcessFunction, RuntimeContext
from pyflink.datastream.state import ValueStateDescriptor
from pyflink.table import Schema, StreamTableEnvironment

# Managed Service for Apache Flink は、CDK で設定した「プロパティ」をこのファイルに置いてくれる
APPLICATION_PROPERTIES_FILE = "/etc/flink/application_properties.json"
PROPERTY_GROUP_ID = "MarketConfig"


def load_properties():
    """CDK の ⑥ で設定したプロパティグループ MarketConfig を読む。"""
    with open(APPLICATION_PROPERTIES_FILE, encoding="utf-8") as f:
        groups = json.load(f)
    for group in groups:
        if group["PropertyGroupId"] == PROPERTY_GROUP_ID:
            return group["PropertyMap"]
    raise RuntimeError(f"プロパティグループ {PROPERTY_GROUP_ID} が見つかりません")


# ------------------------------------------------------------
# 急騰・急落の検知（キー付き状態 = 銘柄ごとに別々の「メモ帳」）
# ------------------------------------------------------------
class SpikeDetector(KeyedProcessFunction):
    def __init__(self, threshold_pct):
        self.threshold_pct = threshold_pct
        self.prev_price = None

    def open(self, runtime_context: RuntimeContext):
        # 「前の価格」を覚えておく状態。key_by した銘柄ごとに別の値が保存され、
        # チェックポイントで自動的に保存される（アプリが再起動しても失われない）
        self.prev_price = runtime_context.get_state(ValueStateDescriptor("prev_price", Types.DOUBLE()))

    def process_element(self, tick, ctx):
        symbol, name, price, event_ms = tick[0], tick[1], tick[2], tick[3]

        prev = self.prev_price.value()  # この銘柄の 1 つ前の価格（最初は None）
        self.prev_price.update(price)  # 次のティックのために今の価格を覚える

        if prev is None or prev <= 0:
            prev, change_pct = price, 0.0
        else:
            change_pct = (price - prev) / prev * 100

        alert = ""
        if change_pct >= self.threshold_pct:
            alert = "SPIKE_UP"  # 急騰
        elif change_pct <= -self.threshold_pct:
            alert = "SPIKE_DOWN"  # 急落

        flink_ms = int(time.time() * 1000)  # 遅延の計測用：Flink が処理した時刻
        yield Row(symbol, name, price, prev, round(change_pct, 3), alert, event_ms, flink_ms)


# 急変検知の出力の形（列名と型）
TICK_SIGNAL_TYPE = Types.ROW_NAMED(
    ["symbol", "name", "price", "prev_price", "change_pct", "alert", "event_ms", "flink_ms"],
    [Types.STRING(), Types.STRING(), Types.DOUBLE(), Types.DOUBLE(), Types.DOUBLE(),
     Types.STRING(), Types.LONG(), Types.LONG()],
)


def main():
    props = load_properties()
    region = props["Region"]
    threshold_pct = float(props.get("SpikeThresholdPct", "3.0"))
    window_sec = int(props.get("MaWindowSeconds", "20"))
    slide_sec = int(props.get("MaSlideSeconds", "2"))

    # Python で書いた処理は、まとめて（バンドルして）Java 側とやり取りする。
    # 既定の 1 秒待ちだと遅延が増えるので、0.1 秒ごとに送るようにする（07 章）
    config = Configuration()
    config.set_string("python.fn-execution.bundle.time", "100")
    config.set_string("python.fn-execution.bundle.size", "100")
    env = StreamExecutionEnvironment.get_execution_environment(config)
    t_env = StreamTableEnvironment.create(env)
    t_env.get_config().set("table.local-time-zone", "Asia/Tokyo")

    # --------------------------------------------------------
    # 1. 入力：Kinesis (ticks) の JSON を「表」として定義する
    # --------------------------------------------------------
    t_env.execute_sql(f"""
        CREATE TABLE ticks (
            symbol   STRING,
            name     STRING,
            price    DOUBLE,
            volume   INT,
            event_ms BIGINT
        ) WITH (
            'connector' = 'kinesis',
            'stream.arn' = '{props["TicksStreamArn"]}',
            'aws.region' = '{region}',
            'source.init.position' = 'LATEST',
            'format' = 'json',
            'json.ignore-parse-errors' = 'true'
        )
    """)

    # --------------------------------------------------------
    # 2. 出力：Kinesis (signals) に 2 種類の JSON を書く
    #    sink.flush-buffer.timeout を短くして、すぐに送るようにする（既定は 5 秒）
    # --------------------------------------------------------
    sink_options = f"""
            'connector' = 'kinesis',
            'stream.arn' = '{props["SignalsStreamArn"]}',
            'aws.region' = '{region}',
            'format' = 'json',
            'sink.flush-buffer.timeout' = '200'
    """
    t_env.execute_sql(f"""
        CREATE TABLE signals_tick (
            kind       STRING,
            symbol     STRING,
            name       STRING,
            price      DOUBLE,
            prev_price DOUBLE,
            change_pct DOUBLE,
            alert      STRING,
            event_ms   BIGINT,
            flink_ms   BIGINT
        ) PARTITIONED BY (symbol) WITH ({sink_options})
    """)
    t_env.execute_sql(f"""
        CREATE TABLE signals_ma (
            kind          STRING,
            symbol        STRING,
            ma            DOUBLE,
            min_price     DOUBLE,
            max_price     DOUBLE,
            ticks         BIGINT,
            last_event_ms BIGINT,
            window_end    STRING
        ) PARTITIONED BY (symbol) WITH ({sink_options})
    """)

    # --------------------------------------------------------
    # 3. 急変検知：表 → DataStream に変えて、銘柄ごとに状態を使って処理する
    # --------------------------------------------------------
    ticks = t_env.to_data_stream(t_env.sql_query("SELECT symbol, name, price, event_ms FROM ticks"))
    tick_signals = (
        ticks
        .key_by(lambda t: t[0], key_type=Types.STRING())  # 銘柄 (symbol) ごとに分ける
        .process(SpikeDetector(threshold_pct), output_type=TICK_SIGNAL_TYPE)
    )

    # DataStream → 表に戻す。event_ms（ミリ秒）を「イベント時刻」にして、
    # 1 秒までの遅れを待つ「ウォーターマーク」を付ける（ウィンドウの締め切りに使う）
    t_env.create_temporary_view(
        "tick_signals",
        t_env.from_data_stream(
            tick_signals,
            Schema.new_builder()
            .column_by_expression("event_time", "TO_TIMESTAMP_LTZ(event_ms, 3)")
            .watermark("event_time", "event_time - INTERVAL '1' SECOND")
            .build(),
        ),
    )

    statements = t_env.create_statement_set()

    # 3-a. 1 ティックずつ（急変の判定つき）そのまま出力する
    statements.add_insert_sql("""
        INSERT INTO signals_tick
        SELECT 'tick', symbol, name, price, prev_price, change_pct, alert, event_ms, flink_ms
        FROM tick_signals
    """)

    # --------------------------------------------------------
    # 4. 移動平均：HOP（スライディング）ウィンドウ
    #    直近 window_sec 秒の平均を、slide_sec 秒ごとに計算する
    #    （window_sec は slide_sec の整数倍にする）
    # --------------------------------------------------------
    statements.add_insert_sql(f"""
        INSERT INTO signals_ma
        SELECT
            'ma',
            symbol,
            ROUND(AVG(price), 2),
            MIN(price),
            MAX(price),
            COUNT(*),
            MAX(event_ms),
            DATE_FORMAT(window_end, 'HH:mm:ss')
        FROM TABLE(
            HOP(TABLE tick_signals, DESCRIPTOR(event_time),
                INTERVAL '{slide_sec}' SECOND, INTERVAL '{window_sec}' SECOND))
        GROUP BY symbol, window_start, window_end
    """)

    # SQL の INSERT と DataStream の処理を 1 つのジョブにまとめて実行する
    statements.attach_as_datastream()
    env.execute("market-dashboard")


if __name__ == "__main__":
    main()
