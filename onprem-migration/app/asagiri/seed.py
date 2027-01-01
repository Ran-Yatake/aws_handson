"""古いサーバーに、架空のデータを入れる。乱数の種を固定しているので、だれがやっても同じデータになる

使い方: python -m asagiri.seed
"""
import datetime
import hashlib
import os
import random

from . import config, db, store

ORDERS = 3000
ACCESS_LOGS = 20000
FILES = 40
AREAS = ("北の里", "みなと町", "川上", "すずかけ台", "夕凪")
SHOPS = ("家具店", "カフェ", "工務店", "雑貨店", "図書室", "保育園")
PRODUCTS = (
    ("CH-01", "丸いす", 12000), ("CH-02", "背もたれいす", 24000), ("TB-01", "小さなテーブル", 38000),
    ("TB-02", "食卓テーブル", 98000), ("SH-01", "壁の棚", 15000), ("SH-02", "本棚", 52000),
    ("BX-01", "道具箱", 8000), ("TY-01", "つみき", 4500),
)
MEMOS = ("", "", "", "角を丸く", "明るい色の木で", "脚を 2 cm 短く", "午前中に届ける", "のし紙あり 🎁")


def many(cur, sql, rows, size=500):
    for start in range(0, len(rows), size):
        cur.executemany(sql, rows[start:start + size])


def seed(cur, files_dir, today=None):
    rnd = random.Random(20270101)
    today = today or datetime.date.today()
    begin = datetime.datetime.combine(today - datetime.timedelta(days=365), datetime.time(9))

    many(cur, "INSERT INTO customers (id, code, name, area) VALUES (%s, %s, %s, %s)", [
        (i, f"C{i:04d}", f"{rnd.choice(AREAS)}の{rnd.choice(SHOPS)} {i:02d}", rnd.choice(AREAS)) for i in range(1, 61)
    ])
    many(cur, "INSERT INTO products (id, code, name, price) VALUES (%s, %s, %s, %s)", [
        (i, code, name, price) for i, (code, name, price) in enumerate(PRODUCTS, 1)
    ])

    orders, items = [], []
    for i in range(1, ORDERS + 1):
        at = begin + datetime.timedelta(minutes=int(364 * 24 * 60 * i / ORDERS))
        status = "発送済み" if i < ORDERS - 120 else rnd.choice(store.STATUSES)
        orders.append((i, f"{at:%Y%m%d}-{i:08x}", rnd.randint(1, 60), status, rnd.choice(MEMOS), at, at))
        for product in rnd.sample(range(1, len(PRODUCTS) + 1), rnd.randint(1, 4)):
            items.append((i, product, rnd.randint(1, 6), PRODUCTS[product - 1][2]))
    many(cur, "INSERT INTO orders (id, order_no, customer_id, status, memo, created_at, updated_at) "
              "VALUES (%s, %s, %s, %s, %s, %s, %s)", orders)
    many(cur, "INSERT INTO order_items (order_id, product_id, quantity, unit_price) VALUES (%s, %s, %s, %s)", items)

    many(cur, "INSERT INTO access_log (logged_at, path, status) VALUES (%s, %s, %s)", [
        (begin + datetime.timedelta(minutes=26 * i), rnd.choice(("/", "/", "/orders")), 200) for i in range(ACCESS_LOGS)
    ])
    many(cur, "INSERT INTO orders_2019_bak (id, order_no, memo) VALUES (%s, %s, %s)", [
        (i, f"2019-{i:05d}", "昔の控え") for i in range(1, 501)
    ])

    os.makedirs(files_dir, exist_ok=True)
    for n in range(FILES):
        order_id = ORDERS - n * 7
        text = f"あさぎり木工 寸法メモ\n注文の番号: {orders[order_id - 1][1]}\n幅 {rnd.randint(30, 180)} cm / 高さ {rnd.randint(30, 200)} cm\n"
        data = (text * rnd.randint(1, 200)).encode("utf-8")
        stored_name = hashlib.sha256(f"file-{n}".encode()).hexdigest()[:24] + ".txt"
        with open(os.path.join(files_dir, stored_name), "wb") as f:
            f.write(data)
        cur.execute(
            "INSERT INTO attachments (order_id, stored_name, original_name, size, created_at) VALUES (%s, %s, %s, %s, %s)",
            (order_id, stored_name, f"寸法メモ-{n + 1:02d}.txt", len(data), orders[order_id - 1][5]),
        )
    for back in range(30, 0, -1):
        store.summarize(cur, today - datetime.timedelta(days=back))


if __name__ == "__main__":
    conf = config.load()
    with db.transaction(db.connect(conf["db"])) as cursor:
        seed(cursor, conf["app"]["files_dir"])
    print("データを入れました")
