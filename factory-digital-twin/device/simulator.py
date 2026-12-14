"""架空のライン（コンベア・プレス機・モーター）のセンサー値を、AWS IoT Core に MQTT で送信する。

使い方:
    python simulator.py                 # 平常運転のデータを 5 秒ごとに送る（Ctrl+C で終了）
    python simulator.py --mode mixed    # ときどき自動で異常を注入する
    python simulator.py --interval 10   # 送信間隔を 10 秒にする

実行中にキーボードから入力できるコマンド（入力して Enter）:
    drift press-01   … press-01 に「じわじわ振動が上がる」異常を注入（ベアリングの摩耗）
    spike motor-01   … motor-01 に「一瞬だけ跳ね上がる」異常を注入（異物の噛み込み）
    normal           … すべての設備を平常に戻す（メンテナンス完了）
    help             … コマンドの一覧

ポイント:
  - 1 台のゲートウェイ（モノ factory-twin-gateway）が、ライン上の 3 台分のデータをまとめて送る
  - トピックは factory/<ライン>/<設備>/telemetry
  - センサー値は factory_model.py のモデルで作る（学習データと同じモデル）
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

from factory_model import EquipmentModel, load_factory

BASE_DIR = pathlib.Path(__file__).resolve().parent
AUTO_EVENT_EVERY = (120, 300)  # mixed モードで異常を起こす間隔（秒）の範囲
AUTO_DRIFT_LENGTH = 360  # mixed モードで drift を続ける秒数（その後メンテナンスで平常に戻る）


class LineSimulator:
    def __init__(self, factory, mode):
        self.line_id = factory["lineId"]
        self.models = {spec["id"]: EquipmentModel(spec) for spec in factory["equipment"]}
        self.names = {spec["id"]: spec["name"] for spec in factory["equipment"]}
        self.mode = mode
        self.lock = threading.Lock()
        self.next_auto_event = time.time() + random.uniform(*AUTO_EVENT_EVERY)
        self.drift_started = {}

    # ---------- 異常の注入 ----------
    def inject(self, kind, equipment_id):
        if equipment_id not in self.models:
            print(f"! 設備 {equipment_id} はありません。{', '.join(self.models)} から選んでください")
            return
        with self.lock:
            model = self.models[equipment_id]
            if kind == "drift":
                model.start_drift()
                self.drift_started[equipment_id] = time.time()
                print(f"＊ {equipment_id}（{self.names[equipment_id]}）に drift（じわじわ上昇）を注入しました")
            else:
                model.start_spike()
                print(f"＊ {equipment_id}（{self.names[equipment_id]}）に spike（一瞬の跳ね上がり）を注入しました")

    def reset(self, equipment_id=None):
        with self.lock:
            for eq_id, model in self.models.items():
                if equipment_id in (None, eq_id):
                    model.reset()
                    self.drift_started.pop(eq_id, None)
        print(f"＊ {equipment_id or 'すべての設備'} を平常に戻しました（メンテナンス完了）")

    def auto_events(self):
        """mixed モード: ときどき自動で異常を起こし、drift は一定時間後に自動で直す。"""
        now = time.time()
        for eq_id, started in list(self.drift_started.items()):
            if now - started > AUTO_DRIFT_LENGTH:
                self.reset(eq_id)
        if now >= self.next_auto_event:
            self.inject(random.choice(["drift", "spike", "spike"]), random.choice(list(self.models)))
            self.next_auto_event = now + random.uniform(*AUTO_EVENT_EVERY)

    # ---------- 1 回分の読み取り ----------
    def read_all(self, dt):
        if self.mode == "mixed":
            self.auto_events()
        with self.lock:
            return {eq_id: model.step(dt) for eq_id, model in self.models.items()}


def command_loop(sim):
    """キーボードからのコマンドを受け付ける（別スレッド）。"""
    while True:
        try:
            line = input().strip().split()
        except EOFError:
            return
        if not line:
            continue
        cmd = line[0].lower()
        if cmd in ("drift", "spike") and len(line) == 2:
            sim.inject(cmd, line[1])
        elif cmd == "normal":
            sim.reset(line[1] if len(line) == 2 else None)
        else:
            print("コマンド: drift <設備ID> / spike <設備ID> / normal [設備ID]   設備ID: " + ", ".join(sim.models))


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
    parser = argparse.ArgumentParser(description="工場ラインのセンサーシミュレーター")
    parser.add_argument("--thing", default="factory-twin-gateway", help="モノの名前（既定: factory-twin-gateway）")
    parser.add_argument("--interval", type=int, default=5, help="送信間隔（秒、既定: 5）")
    parser.add_argument("--mode", choices=["normal", "mixed"], default="normal", help="mixed: ときどき自動で異常を注入")
    parser.add_argument("--port", type=int, default=8883, choices=[8883, 443], help="接続ポート（既定: 8883）")
    args = parser.parse_args()

    config_path = BASE_DIR / f"config.{args.thing}.json"
    if not config_path.exists():
        sys.exit(f"{config_path.name} がありません。先に python register_device.py を実行してください。")
    config = json.loads(config_path.read_text())

    factory = load_factory()
    sim = LineSimulator(factory, args.mode)
    connection = connect(config, args.port)
    threading.Thread(target=command_loop, args=(sim,), daemon=True).start()

    print(f"factory/{sim.line_id}/<設備>/telemetry への送信を開始します（モード: {args.mode}、Ctrl+C で終了）")
    print("異常を注入するには、drift press-01 や spike motor-01 と入力して Enter を押します")
    try:
        while True:
            ts = int(time.time() * 1000)
            readings = sim.read_all(args.interval)
            for eq_id, reading in readings.items():
                message = {"ts": ts, **reading}
                connection.publish(
                    topic=f"factory/{sim.line_id}/{eq_id}/telemetry",
                    payload=json.dumps(message),
                    qos=mqtt.QoS.AT_LEAST_ONCE,
                )
            now = datetime.now().strftime("%H:%M:%S")
            summary = " / ".join(
                f"{eq_id} {r['temperature']:.1f}℃ {r['vibration']:.2f}mm/s {r['current']:.1f}A"
                + ("" if r["injected"] == "none" else f" [{r['injected']}]")
                for eq_id, r in readings.items()
            )
            print(f"[{now}] {summary}")
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print()
    finally:
        connection.disconnect().result()
        print("切断しました")


if __name__ == "__main__":
    main()
