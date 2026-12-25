"""ことり文具店（架空のお店）のデータを作る部品。ほかのスクリプトから読み込んで使う。

乱数の種を固定しているので、だれが実行しても同じデータになる。
"""
import random
from datetime import date, timedelta
from decimal import Decimal

ORDERS_TABLE = "kotori-orders"
PRODUCTS_TABLE = "kotori-products"
STATUS_INDEX = "status-orderId-index"  # GSI（04 章で作る）
AMOUNT_INDEX = "customerId-amount-index"  # LSI（03 章でテーブルと一緒に作る）
REGION = "ap-northeast-1"

# (商品 ID, 名前, 価格, 在庫)
PRODUCTS = [
    ("P-101", "ことりのノート A5", 480, 200),
    ("P-102", "羽ペン風ボールペン", 350, 300),
    ("P-103", "巣箱のペン立て", 1800, 40),
    ("P-104", "木の実マスキングテープ", 280, 500),
    ("P-105", "空色インクの万年筆", 5400, 15),
    ("P-106", "森の便せんセット", 720, 120),
    ("P-107", "しおりクリップ 5 個", 420, 260),
    ("P-108", "渡り鳥の卓上カレンダー", 1300, 80),
    ("P-109", "たまご型けしゴム", 160, 600),
    ("P-110", "限定 金のことり文鎮", 9800, 3),
]
NOTE = (
    "ご注文ありがとうございます。商品は小さな箱に入れて、紙の緩衝材で包んでお届けします。"
    "割れやすいものは別の袋に分けています。ギフト包装をご希望の場合は、発送の前日までにお知らせください。"
)


def make_products() -> list[dict]:
    return [
        {"productId": pid, "name": name, "price": price, "stock": stock}
        for pid, name, price, stock in PRODUCTS
    ]


def make_orders(count: int = 3000, customers: int = 100) -> list[dict]:
    """注文を作る。C-001 さんは常連で、全体の 2% ほどを注文している。"""
    rnd = random.Random(20261201)
    start = date(2026, 7, 1)
    days = 170
    ordered = sorted(rnd.randrange(days) for _ in range(count))
    orders, seq, prev = [], 0, None
    for d in ordered:
        seq = seq + 1 if d == prev else 1
        prev = d
        day = start + timedelta(days=d)
        cust = 1 if rnd.random() < 0.02 else rnd.randint(2, customers)
        lines, amount = [], 0
        for pid, name, price, _ in rnd.sample(PRODUCTS[:9], rnd.randint(1, 3)):
            qty = rnd.randint(1, 3)
            lines.append({"productId": pid, "name": name, "qty": qty, "price": price})
            amount += price * qty
        # 最後の 1 週間の注文の多くは、まだ発送していない
        if d >= days - 7:
            status = "PENDING" if rnd.random() < 0.7 else "SHIPPED"
        else:
            status = "CANCELLED" if rnd.random() < 0.02 else "SHIPPED"
        orders.append({
            "customerId": f"C-{cust:03d}",
            "orderId": f"{day:%Y%m%d}-{seq:04d}",  # 先頭が日付なので、並べると古い順になる
            "status": status,
            "amount": amount,
            "items": lines,
            "note": NOTE,
        })
    return orders


# ---- 項目の大きさ（公式ドキュメントの計算方法による「おおよそ」） ----
def _size(v) -> int:
    if isinstance(v, bool) or v is None:
        return 1
    if isinstance(v, (int, Decimal)):
        digits = str(abs(v)).replace(".", "").strip("0")
        return (len(digits) + 1) // 2 + 1
    if isinstance(v, str):
        return len(v.encode("utf-8"))
    if isinstance(v, list):
        return 3 + sum(_size(x) + 1 for x in v)
    if isinstance(v, dict):
        return 3 + sum(len(k.encode("utf-8")) + _size(x) + 1 for k, x in v.items())
    raise TypeError(type(v))


def item_size(item: dict) -> int:
    """属性の名前 + 値のバイト数の合計。"""
    return sum(len(k.encode("utf-8")) + _size(v) for k, v in item.items())
