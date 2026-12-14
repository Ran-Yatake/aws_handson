"""配送バイクの GPS を模擬して、AWS IoT Core に MQTT で位置を送信する。

使い方:
    python simulator.py                    # 既定のルートを周回（Ctrl+C で終了）
    python simulator.py --speed 15         # 速度を変える（メートル/秒）
    python simulator.py --jitter 20        # GPS のブレ（メートル）を加える

ルート: 配送センター（東京駅）→ お客様A（日比谷公園）→ お客様B（有楽町）→ 配送センター
お客様の場所では 30 秒間止まる（配達中）。

実機（GPS 付きの Raspberry Pi など）にする場合は read_gps() だけを書き換えればよい。
"""

import argparse
import json
import math
import pathlib
import random
import sys
import time
from datetime import datetime

from awscrt import mqtt
from awsiot import mqtt_connection_builder

BASE_DIR = pathlib.Path(__file__).resolve().parent
EARTH_RADIUS_M = 6_371_000

# (緯度, 経度, 名前, 停車秒数)。名前があるのは立ち寄り地点
ROUTE = [
    (35.6812, 139.7671, "配送センター（東京駅）", 0),
    (35.6838, 139.7620, None, 0),
    (35.6795, 139.7575, None, 0),
    (35.6735, 139.7560, "お客様A（日比谷公園）", 30),
    (35.6725, 139.7600, None, 0),
    (35.6751, 139.7630, "お客様B（有楽町）", 30),
    (35.6785, 139.7665, None, 0),
]


def distance_m(lat1, lon1, lat2, lon2):
    """2 地点間の距離（メートル）。ハーバーサイン公式で地球を球として計算する。"""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(a))


class RouteSimulator:
    """ルート上を一定の速度で移動し、interval 秒ごとの位置を返す。"""

    def __init__(self, speed, interval, jitter):
        self.speed = speed
        self.interval = interval
        self.jitter = jitter
        self.segment = 0  # 今いる区間（ROUTE[segment] → ROUTE[segment + 1]）
        self.progress_m = 0.0  # 区間の中で進んだ距離
        self.wait_left = 0  # 停車の残り秒数
        self.battery = 100.0

    def step(self):
        start = ROUTE[self.segment]
        end = ROUTE[(self.segment + 1) % len(ROUTE)]
        length = distance_m(start[0], start[1], end[0], end[1])
        moving = self.wait_left <= 0

        if moving:
            self.progress_m += self.speed * self.interval
            if self.progress_m >= length:
                # 次の地点に到着
                self.segment = (self.segment + 1) % len(ROUTE)
                self.progress_m = 0.0
                lat, lon, name, wait = end
                if name:
                    print(f"  ★ {name} に着きました" + (f"（{wait} 秒停車）" if wait else ""))
                self.wait_left = wait
                return self._with_noise(lat, lon), 0.0
        else:
            self.wait_left -= self.interval

        # 区間内の位置を直線で補間する（短い距離なのでこれで十分）
        ratio = min(self.progress_m / length, 1.0) if length else 1.0
        lat = start[0] + (end[0] - start[0]) * ratio
        lon = start[1] + (end[1] - start[1]) * ratio
        return self._with_noise(lat, lon), (self.speed if moving else 0.0)

    def _with_noise(self, lat, lon):
        if self.jitter <= 0:
            return lat, lon
        # メートル → 度 に換算してランダムなブレを加える
        dlat = random.uniform(-self.jitter, self.jitter) / 111_320
        dlon = random.uniform(-self.jitter, self.jitter) / (111_320 * math.cos(math.radians(lat)))
        return lat + dlat, lon + dlon


simulator = None


def read_gps():
    """GPS を読む。実機ではここを GPS モジュールの読み取りコードに置き換える。"""
    (lat, lon), speed = simulator.step()
    simulator.battery = max(simulator.battery - 0.02, 5.0)
    return {"lat": round(lat, 6), "lon": round(lon, 6), "speed": round(speed, 1), "battery": round(simulator.battery)}


def connect(config, port):
    connection = mqtt_connection_builder.mtls_from_path(
        endpoint=config["endpoint"],
        port=port,  # 学校などで 8883 が塞がれている場合は 443 を使う
        cert_filepath=str(BASE_DIR / config["certFile"]),
        pri_key_filepath=str(BASE_DIR / config["keyFile"]),
        ca_filepath=str(BASE_DIR / config["caFile"]),
        client_id=config["thingName"],  # ポリシーの都合上、クライアント ID = モノの名前 にする
        clean_session=True,
        keep_alive_secs=30,
        on_connection_interrupted=lambda **kw: print(f"! 接続が切れました: {kw.get('error')}"),
        on_connection_resumed=lambda **kw: print("接続が復旧しました"),
    )
    print(f"{config['endpoint']} に {config['thingName']} として接続しています...")
    connection.connect().result()
    print("接続しました！")
    return connection


def main():
    global simulator
    parser = argparse.ArgumentParser(description="配送バイクの GPS シミュレーター")
    parser.add_argument("--thing", default="delivery-01", help="モノの名前（既定: delivery-01）")
    parser.add_argument("--interval", type=int, default=5, help="送信間隔（秒、既定: 5）")
    parser.add_argument("--speed", type=float, default=8.0, help="速度（メートル/秒、既定: 8 ≒ 時速 29km）")
    parser.add_argument("--jitter", type=float, default=0.0, help="GPS のブレ（メートル、既定: 0）")
    parser.add_argument("--port", type=int, default=8883, choices=[8883, 443], help="接続ポート（既定: 8883）")
    args = parser.parse_args()

    config_path = BASE_DIR / f"config.{args.thing}.json"
    if not config_path.exists():
        sys.exit(f"{config_path.name} がありません。先に python register_device.py --thing {args.thing} を実行してください。")
    config = json.loads(config_path.read_text())

    simulator = RouteSimulator(args.speed, args.interval, args.jitter)
    connection = connect(config, args.port)
    topic = f"tracker/{config['thingName']}/location"
    print(f"{topic} への送信を開始します（Ctrl+C で終了）")
    try:
        while True:
            message = read_gps()
            message["ts"] = int(time.time() * 1000)
            connection.publish(topic=topic, payload=json.dumps(message), qos=mqtt.QoS.AT_LEAST_ONCE)
            now = datetime.now().strftime("%H:%M:%S")
            print(
                f"[{now}] 送信: 緯度 {message['lat']:.5f} / 経度 {message['lon']:.5f} / "
                f"速度 {message['speed']} m/s / 電池 {message['battery']}%"
            )
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print()
    finally:
        connection.disconnect().result()
        print("切断しました")


if __name__ == "__main__":
    main()
