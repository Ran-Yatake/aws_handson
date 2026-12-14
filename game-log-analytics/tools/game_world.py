"""架空のゲーム「ほしくずアイランド」の世界とプレイヤーの動きを作るモジュール。

game_simulator.py（リアルタイムに Kinesis へ送る）と backfill_history.py（過去 14 日分を S3 に置く）の
両方から使う。実在のゲーム・企業とは関係ありません。

マップは 4 × 4 = 16 エリア。行 A〜D、列 1〜4 で、右下（D4）に行くほど強い敵が出る。

          1               2               3               4
  A  はじまりの村    風の草原        水晶の湖        北の見張り塔
  B  霧の森          旅人の宿場      古代遺跡        氷の洞窟
  C  毒の沼地        交易都市        灼熱の砂漠      雷の峡谷
  D  海賊の入り江    黒曜の鉱山      竜の谷          魔王の城

「竜の谷 (D3)」には強いボスがいて、レベル 12 未満だとよく倒される（= 離脱の原因になりやすい）。
"""

import random
import uuid
from datetime import datetime, timedelta, timezone

JST = timezone(timedelta(hours=9))
CELL = 100  # 1 エリアの大きさ（座標の単位）

# area_id: (名前, 種類, 推奨レベル)
AREAS = {
    "A1": ("はじまりの村", "town", 1),
    "A2": ("風の草原", "field", 1),
    "A3": ("水晶の湖", "field", 3),
    "A4": ("北の見張り塔", "dungeon", 6),
    "B1": ("霧の森", "field", 2),
    "B2": ("旅人の宿場", "town", 1),
    "B3": ("古代遺跡", "dungeon", 5),
    "B4": ("氷の洞窟", "dungeon", 8),
    "C1": ("毒の沼地", "field", 4),
    "C2": ("交易都市", "town", 1),
    "C3": ("灼熱の砂漠", "field", 7),
    "C4": ("雷の峡谷", "dungeon", 11),
    "D1": ("海賊の入り江", "field", 6),
    "D2": ("黒曜の鉱山", "dungeon", 9),
    "D3": ("竜の谷", "dungeon", 10),
    "D4": ("魔王の城", "dungeon", 15),
}
TOWNS = [a for a, v in AREAS.items() if v[1] == "town"]
BOSS_AREA = "D3"
BOSS_SAFE_LEVEL = 12
MAX_LEVEL = 20

# 敵の名前（kill の target / death の原因）
MONSTERS = {
    "field": ["スライム", "ウルフ", "ゴブリン", "サソリ", "大ガニ"],
    "dungeon": ["スケルトン", "ゴーレム", "ワイバーン", "ミミック", "ダークナイト"],
}
BOSS_MONSTER = "炎竜ヴァルグラン"

# 課金アイテム: (名前, 価格(円), 重み)
SHOP = [
    ("回復薬セット", 120, 50),
    ("復活の羽", 360, 30),
    ("限定スキン", 980, 12),
    ("ジェム1000個", 1600, 8),
]
PLATFORMS = [("ios", 45), ("android", 40), ("pc", 15)]


def area_position(area_id, rng):
    """エリア内のランダムな座標を返す（行 A〜D が y、列 1〜4 が x）。"""
    row = "ABCD".index(area_id[0])
    col = int(area_id[1]) - 1
    return round(col * CELL + rng.uniform(5, CELL - 5), 1), round(row * CELL + rng.uniform(5, CELL - 5), 1)


def neighbors(area_id):
    row = "ABCD".index(area_id[0])
    col = int(area_id[1]) - 1
    result = []
    for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        r, c = row + dr, col + dc
        if 0 <= r < 4 and 0 <= c < 4:
            result.append(f"{'ABCD'[r]}{c + 1}")
    return result


def distance(a, b):
    """2 つのエリアのマス目の距離（縦横の移動回数）。"""
    return abs("ABCD".index(a[0]) - "ABCD".index(b[0])) + abs(int(a[1]) - int(b[1]))


def to_iso(ts_ms):
    return datetime.fromtimestamp(ts_ms / 1000, tz=timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


class Player:
    """1 人のプレイヤー。step() を呼ぶたびに 1 つ行動して、イベントのリストを返す。"""

    def __init__(self, player_id, rng):
        self.player_id = player_id
        self.rng = rng
        self.platform = rng.choices([p for p, _ in PLATFORMS], weights=[w for _, w in PLATFORMS])[0]
        self.level = 1
        self.xp = 0
        self.area_id = "A1"
        self.feathers = 0  # 復活の羽（竜の谷で倒されにくくなる）
        self.skill = rng.uniform(0.7, 1.3)  # プレイのうまさ（1 より大きいほど倒されにくい）
        self.session_id = None
        self.session_deaths = {}  # このセッションでエリアごとに何回倒されたか
        self.total_spent = 0

    # ---------- セッション ----------
    @property
    def online(self):
        return self.session_id is not None

    def login(self, ts_ms):
        self.session_id = uuid.uuid4().hex[:12]
        self.session_deaths = {}
        self.area_id = self.rng.choice(TOWNS) if self.level > 1 else "A1"
        return [self._event("login", ts_ms)]

    def logout(self, ts_ms):
        event = self._event("logout", ts_ms)
        self.session_id = None
        return [event]

    # ---------- 行動 ----------
    def step(self, ts_ms, hotspot=None):
        """ログイン中のプレイヤーが 1 つ行動する。hotspot のエリアは倒されやすくなる（イベント発生中）。"""
        name, kind, rec_level = AREAS[self.area_id]
        r = self.rng.random()

        if kind == "town":
            if r < 0.06:
                return self._purchase(ts_ms)
            return self._move(ts_ms)

        # フィールド・ダンジョン: 倒される / 倒す / 移動
        if r < self._death_chance(hotspot):
            return self._death(ts_ms)
        if r < 0.65:
            return self._kill(ts_ms)
        return self._move(ts_ms)

    def _death_chance(self, hotspot):
        _, kind, rec_level = AREAS[self.area_id]
        gap = rec_level - self.level  # 推奨レベルより低いほど危ない
        chance = 0.04 + max(gap, 0) * 0.05
        if kind == "dungeon":
            chance += 0.03
        if self.area_id == BOSS_AREA and self.level < BOSS_SAFE_LEVEL:
            chance += 0.25 - min(self.feathers, 3) * 0.05  # ボスの壁（復活の羽で少し楽になる）
        if self.area_id == hotspot:
            chance += 0.25
        return min(chance / self.skill, 0.6)

    def _move(self, ts_ms):
        candidates = neighbors(self.area_id)
        # 自分のレベルに合ったエリアに行きやすい（高すぎるエリアは避ける）
        weights = []
        for a in candidates:
            _, kind, rec = AREAS[a]
            w = 3.0 if rec <= self.level + 1 else 0.6
            if kind == "town":
                w = 1.5
            if self.level >= 8 and distance(a, BOSS_AREA) < distance(self.area_id, BOSS_AREA):
                w *= 2.5  # レベル 8 を超えると、経験値がおいしい竜の谷を目指したくなる
            weights.append(w)
        self.area_id = self.rng.choices(candidates, weights=weights)[0]
        return [self._event("move", ts_ms)]

    def _kill(self, ts_ms):
        _, kind, _ = AREAS[self.area_id]
        target = BOSS_MONSTER if self.area_id == BOSS_AREA and self.rng.random() < 0.2 else self.rng.choice(MONSTERS[kind])
        events = [self._event("kill", ts_ms, target=target)]
        self.xp += 3 if self.area_id == BOSS_AREA else 1
        if self.xp >= self.level * 2 and self.level < MAX_LEVEL:
            self.level += 1
            self.xp = 0
            events.append(self._event("level_up", ts_ms + 1))
        return events

    def _death(self, ts_ms):
        _, kind, _ = AREAS[self.area_id]
        cause = BOSS_MONSTER if self.area_id == BOSS_AREA and self.level < BOSS_SAFE_LEVEL else self.rng.choice(MONSTERS[kind])
        events = [self._event("death", ts_ms, target=cause)]
        self.session_deaths[self.area_id] = self.session_deaths.get(self.area_id, 0) + 1
        if self.feathers and self.area_id == BOSS_AREA:
            self.feathers -= 1
        # 倒されたら近くの町で復活する
        self.area_id = min(TOWNS, key=lambda t: distance(t, self.area_id))
        return events

    def _purchase(self, ts_ms):
        name, price, _ = self.rng.choices(SHOP, weights=[w for *_, w in SHOP])[0]
        if name == "復活の羽":
            self.feathers += 1
        self.total_spent += price
        return [self._event("purchase", ts_ms, item=name, amount=price)]

    # ---------- 離脱のしやすさ（backfill 用） ----------
    def churn_chance(self):
        """セッションの後で「もう遊ばない」と決める確率。竜の谷で何度も倒されると高くなる。"""
        chance = 0.06
        boss_deaths = self.session_deaths.get(BOSS_AREA, 0)
        if boss_deaths >= 2:
            chance += 0.5
        elif boss_deaths == 1:
            chance += 0.15
        if sum(self.session_deaths.values()) >= 6:
            chance += 0.05
        if self.total_spent > 0:
            chance -= 0.08  # 課金したプレイヤーは続けやすい
        return max(min(chance, 0.9), 0.03)

    # ---------- イベントの形 ----------
    def _event(self, event_type, ts_ms, target=None, item=None, amount=None):
        x, y = area_position(self.area_id, self.rng)
        return {
            "event_id": uuid.uuid4().hex,
            "event_type": event_type,
            "ts": ts_ms,
            "event_time": to_iso(ts_ms),
            "player_id": self.player_id,
            "session_id": self.session_id,
            "platform": self.platform,
            "area_id": self.area_id,
            "x": x,
            "y": y,
            "level": self.level,
            "target": target,
            "item": item,
            "amount": amount,
        }


def new_rng(seed=None):
    return random.Random(seed)
