"""架空のライン（コンベア・プレス機・モーター）のセンサー値を作る「ものまね」モデル。

simulator.py（IoT Core に送る）と tools/make_training_data.py（学習データを作る）の両方が使う。
同じモデルを使うので、「学習したときの平常」と「本番で届く平常」がそろう。

注入できる異常:
  drift … 軸受け（ベアリング）の摩耗。数分かけて振動と温度がじわじわ上がる
  spike … 異物の噛み込み。一瞬だけ電流と振動が跳ね上がる
"""

import json
import math
import pathlib
import random

FACTORY_JSON = pathlib.Path(__file__).resolve().parent.parent / "infra" / "factory.json"
DRIFT_SECONDS = 240  # drift が最大になるまでの秒数
SPIKE_STEPS = 2  # spike が続くデータの件数


def load_factory():
    return json.loads(FACTORY_JSON.read_text(encoding="utf-8"))


class EquipmentModel:
    """設備 1 台分。step() を呼ぶたびに、次のセンサー値を返す。"""

    def __init__(self, spec, rng=None):
        self.spec = spec
        self.rng = rng or random.Random()
        self.t = self.rng.uniform(0, 600)  # 稼働の位相をずらす
        self.temperature = spec["nominal"]["temperature"]
        self.drift_elapsed = None  # None = 摩耗なし
        self.spike_left = 0

    # ---------- 異常の注入 ----------
    def start_drift(self):
        self.drift_elapsed = 0.0

    def start_spike(self):
        self.spike_left = SPIKE_STEPS

    def reset(self):
        self.drift_elapsed = None
        self.spike_left = 0

    @property
    def injected(self):
        if self.spike_left > 0:
            return "spike"
        if self.drift_elapsed is not None:
            return "drift"
        return "none"

    # ---------- 1 ステップ進める ----------
    def step(self, dt=5.0):
        nominal, sigma, g = self.spec["nominal"], self.spec["sigma"], self.rng.gauss
        self.t += dt

        # 生産の負荷は、ゆっくり波打つ（10 分周期）
        load = 1.0 + 0.06 * math.sin(2 * math.pi * self.t / 600) + g(0, 0.02)

        current = nominal["current"] * load + g(0, sigma["current"] * 0.5)
        vibration = nominal["vibration"] * (0.95 + 0.05 * load) + g(0, sigma["vibration"] * 0.6)
        if self.spec["type"] == "press":
            # プレス機は打ち抜きのたびに振動が増える（約 20 秒周期）
            vibration += sigma["vibration"] * 0.6 * math.sin(2 * math.pi * self.t / 20)

        # 温度は電流（負荷）に少し遅れてついていく
        target_temp = nominal["temperature"] + (load - 1.0) * 8 * sigma["temperature"]
        self.temperature += (target_temp - self.temperature) * 0.1 + g(0, sigma["temperature"] * 0.25)
        temperature = self.temperature

        injected = self.injected
        if self.drift_elapsed is not None:
            level = min(self.drift_elapsed / DRIFT_SECONDS, 1.0)  # 0 → 1 にじわじわ
            vibration += level * 7 * sigma["vibration"]
            temperature += level * 5 * sigma["temperature"]
            current += level * 2 * sigma["current"]
            self.drift_elapsed += dt
        if self.spike_left > 0:
            current += 7 * sigma["current"]
            vibration += 9 * sigma["vibration"]
            self.spike_left -= 1

        return {
            "temperature": round(temperature, 2),
            "vibration": round(max(vibration, 0.0), 3),
            "current": round(max(current, 0.0), 2),
            "injected": injected,
        }


def to_features(reading, spec):
    """Lambda (scorer) と同じ標準化。平常時の平均を 0、標準偏差を 1 にそろえる。"""
    return [
        (reading[name] - spec["nominal"][name]) / spec["sigma"][name]
        for name in ("temperature", "vibration", "current")
    ]
