"""デスクのセンサー（温度・湿度・CO2）を模擬して、AWS IoT Core に MQTT で送信する。

使い方:
    python simulator.py                # config.desk-01.json を使って送信開始（Ctrl+C で終了）
    python simulator.py --thing desk-02

ポイント:
  - 接続は MQTT over TLS（ポート 8883）。X.509 証明書で「本物のデバイス」であることを証明する
  - テレメトリーは desk/<モノの名前>/telemetry というトピックに送る
  - Device Shadow の desired.intervalSec を見て、送信間隔を変更する
  - 実機（Raspberry Pi + センサー）にする場合は read_sensor() だけを書き換えればよい
"""

import argparse
import json
import pathlib
import random
import sys
import threading
import time
from datetime import datetime

from awscrt import mqtt
from awsiot import mqtt_connection_builder

BASE_DIR = pathlib.Path(__file__).resolve().parent
MIN_INTERVAL, MAX_INTERVAL = 1, 300


class FakeDeskSensor:
    """窓を閉めた部屋で CO2 がじわじわ上がり、換気すると一気に下がる様子を模擬する。"""

    def __init__(self, co2_start=600):
        self.temperature = 24.0
        self.humidity = 45.0
        self.co2 = float(co2_start)
        self.window_open = False

    def read(self):
        self.temperature += random.uniform(-0.15, 0.15)
        self.humidity += random.uniform(-0.5, 0.5)
        if self.window_open:
            self.co2 -= random.uniform(80, 120)
            if self.co2 < 500:
                self.window_open = False
                print("  （窓を閉めました）")
        else:
            self.co2 += random.uniform(15, 40)
            if self.co2 > 1300:
                self.window_open = True
                print("  （窓を開けました）")
        self.temperature = min(max(self.temperature, 18.0), 30.0)
        self.humidity = min(max(self.humidity, 30.0), 70.0)
        self.co2 = max(self.co2, 420.0)
        return {
            "temperature": round(self.temperature, 1),
            "humidity": round(self.humidity, 1),
            "co2": round(self.co2),
        }


sensor = FakeDeskSensor()


def read_sensor():
    """センサー値を読む。実機ではここを SCD41 などの読み取りコードに置き換える。"""
    return sensor.read()


class DeskDevice:
    def __init__(self, config, interval, port=8883):
        self.config = config
        self.port = port
        self.thing = config["thingName"]
        self.interval = interval
        self.wakeup = threading.Event()  # 送信間隔が変わったら待機を中断するための合図
        self.connection = None

    # ---------- 接続 ----------
    def connect(self):
        self.connection = mqtt_connection_builder.mtls_from_path(
            endpoint=self.config["endpoint"],
            port=self.port,  # 学校などで 8883 が塞がれている場合は 443 を使う
            cert_filepath=str(BASE_DIR / self.config["certFile"]),
            pri_key_filepath=str(BASE_DIR / self.config["keyFile"]),
            ca_filepath=str(BASE_DIR / self.config["caFile"]),
            client_id=self.thing,  # ポリシーの都合上、クライアント ID = モノの名前 にする
            clean_session=False,
            keep_alive_secs=30,
            on_connection_interrupted=lambda **kw: print(f"! 接続が切れました: {kw.get('error')}"),
            on_connection_resumed=lambda **kw: print("接続が復旧しました"),
        )
        print(f"{self.config['endpoint']} に {self.thing} として接続しています...")
        self.connection.connect().result()
        print("接続しました！")

    # ---------- Device Shadow ----------
    def shadow_topic(self, suffix):
        return f"$aws/things/{self.thing}/shadow/{suffix}"

    def setup_shadow(self):
        for suffix, callback in [
            ("update/delta", self.on_shadow_delta),
            ("get/accepted", self.on_shadow_get_accepted),
            ("get/rejected", self.on_shadow_get_rejected),
        ]:
            future, _ = self.connection.subscribe(
                topic=self.shadow_topic(suffix), qos=mqtt.QoS.AT_LEAST_ONCE, callback=callback
            )
            future.result()
        # 起動時に Shadow を取得して、オフライン中に変更された desired を反映する
        self.connection.publish(topic=self.shadow_topic("get"), payload="{}", qos=mqtt.QoS.AT_LEAST_ONCE)

    def on_shadow_get_accepted(self, topic, payload, **kwargs):
        state = json.loads(payload).get("state", {})
        desired = state.get("desired", {}).get("intervalSec")
        print(f"Shadow を取得しました: desired={state.get('desired')} reported={state.get('reported')}")
        if desired is not None:
            self.apply_interval(desired)
        else:
            self.report_interval()

    def on_shadow_get_rejected(self, topic, payload, **kwargs):
        # Shadow がまだ無い（404）場合は、今の設定を reported として書き込んで作る
        print("Shadow がまだありません。今の設定を報告します。")
        self.report_interval()

    def on_shadow_delta(self, topic, payload, **kwargs):
        delta = json.loads(payload).get("state", {})
        print(f"Shadow の delta を受信しました: {delta}")
        if "intervalSec" in delta:
            self.apply_interval(delta["intervalSec"])

    def apply_interval(self, value):
        try:
            new_interval = int(value)
        except (TypeError, ValueError):
            print(f"! intervalSec が数値ではありません: {value}")
            return
        new_interval = min(max(new_interval, MIN_INTERVAL), MAX_INTERVAL)
        if new_interval != self.interval:
            print(f"送信間隔を {self.interval} 秒 → {new_interval} 秒に変更します")
            self.interval = new_interval
            self.wakeup.set()
        self.report_interval()

    def report_interval(self):
        payload = {"state": {"reported": {"intervalSec": self.interval}}}
        self.connection.publish(
            topic=self.shadow_topic("update"), payload=json.dumps(payload), qos=mqtt.QoS.AT_LEAST_ONCE
        )

    # ---------- テレメトリー送信 ----------
    def run(self):
        topic = f"desk/{self.thing}/telemetry"
        print(f"{topic} への送信を開始します（Ctrl+C で終了）")
        while True:
            message = read_sensor()
            message["ts"] = int(time.time() * 1000)
            self.connection.publish(topic=topic, payload=json.dumps(message), qos=mqtt.QoS.AT_LEAST_ONCE)
            now = datetime.now().strftime("%H:%M:%S")
            print(
                f"[{now}] 送信: 温度 {message['temperature']}℃ / 湿度 {message['humidity']}% / "
                f"CO2 {message['co2']} ppm （次は {self.interval} 秒後）"
            )
            self.wakeup.wait(self.interval)
            self.wakeup.clear()

    def disconnect(self):
        if self.connection:
            self.connection.disconnect().result()
            print("切断しました")


def main():
    parser = argparse.ArgumentParser(description="デスク環境センサーのシミュレーター")
    parser.add_argument("--thing", default="desk-01", help="モノの名前（既定: desk-01）")
    parser.add_argument("--interval", type=int, default=10, help="送信間隔（秒、既定: 10）")
    parser.add_argument("--port", type=int, default=8883, choices=[8883, 443], help="接続ポート（既定: 8883）")
    parser.add_argument("--co2-start", type=int, default=600, help="CO2 の初期値（ppm）")
    args = parser.parse_args()

    config_path = BASE_DIR / f"config.{args.thing}.json"
    if not config_path.exists():
        sys.exit(f"{config_path.name} がありません。先に python register_device.py --thing {args.thing} を実行してください。")

    global sensor
    sensor = FakeDeskSensor(co2_start=args.co2_start)

    device = DeskDevice(json.loads(config_path.read_text()), args.interval, args.port)
    try:
        device.connect()
        device.setup_shadow()
        device.run()
    except KeyboardInterrupt:
        print()
    finally:
        device.disconnect()


if __name__ == "__main__":
    main()
