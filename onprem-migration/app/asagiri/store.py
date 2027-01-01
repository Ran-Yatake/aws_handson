"""注文台帳のデータ操作。SQL はここに集める"""
import datetime
import secrets

STATUSES = ("受付", "製作中", "発送済み")


class NotFound(Exception):
    pass


class Invalid(Exception):
    pass


def now():
    return datetime.datetime.now().replace(microsecond=0)


def _one(cur, sql, params=()):
    cur.execute(sql, params)
    row = cur.fetchone()
    return dict(zip([d[0] for d in cur.description], row)) if row else None


def _all(cur, sql, params=()):
    cur.execute(sql, params)
    names = [d[0] for d in cur.description]
    return [dict(zip(names, r)) for r in cur.fetchall()]


def customers(cur):
    return _all(cur, "SELECT id, code, name, area FROM customers ORDER BY id")


def products(cur):
    return _all(cur, "SELECT id, code, name, price FROM products ORDER BY id")


def recent_orders(cur, limit=30):
    return _all(
        cur,
        "SELECT o.id, o.order_no, c.name AS customer, o.status, o.memo, o.created_at, "
        "(SELECT COALESCE(SUM(i.quantity * i.unit_price), 0) FROM order_items i WHERE i.order_id = o.id) AS amount "
        "FROM orders o JOIN customers c ON c.id = o.customer_id ORDER BY o.id DESC LIMIT %s",
        (limit,),
    )


def totals(cur):
    return _one(cur, "SELECT COUNT(*) AS orders, COALESCE(MAX(id), 0) AS last_id FROM orders")


def get_order(cur, order_no):
    order = _one(
        cur,
        "SELECT o.id, o.order_no, o.status, o.memo, o.created_at, o.updated_at, c.name AS customer, c.area "
        "FROM orders o JOIN customers c ON c.id = o.customer_id WHERE o.order_no = %s",
        (order_no,),
    )
    if not order:
        raise NotFound(order_no)
    order["items"] = _all(
        cur,
        "SELECT p.name, i.quantity, i.unit_price FROM order_items i JOIN products p ON p.id = i.product_id "
        "WHERE i.order_id = %s ORDER BY i.id",
        (order["id"],),
    )
    order["files"] = _all(
        cur,
        "SELECT stored_name, original_name, size FROM attachments WHERE order_id = %s ORDER BY id",
        (order["id"],),
    )
    return order


def create_order(cur, customer_id, items, memo="", at=None):
    """items は [(product_id, quantity), ...]。単価は、そのときの商品の価格を写しておく"""
    if not items or any(q < 1 or q > 999 for _, q in items):
        raise Invalid("数量は 1〜999 で入れてください")
    if len(memo) > 500:
        raise Invalid("メモは 500 文字までです")
    if not _one(cur, "SELECT id FROM customers WHERE id = %s", (customer_id,)):
        raise Invalid("その得意先はありません")
    at = at or now()
    order_no = f"{at:%Y%m%d}-{secrets.token_hex(4)}"
    cur.execute(
        "INSERT INTO orders (order_no, customer_id, status, memo, created_at, updated_at) VALUES (%s, %s, %s, %s, %s, %s)",
        (order_no, customer_id, STATUSES[0], memo, at, at),
    )
    order_id = cur.lastrowid
    for product_id, quantity in items:
        product = _one(cur, "SELECT price FROM products WHERE id = %s", (product_id,))
        if not product:
            raise Invalid("その商品はありません")
        cur.execute(
            "INSERT INTO order_items (order_id, product_id, quantity, unit_price) VALUES (%s, %s, %s, %s)",
            (order_id, product_id, quantity, product["price"]),
        )
    return order_no


def advance(cur, order_no):
    """受付 → 製作中 → 発送済み と進める"""
    order = _one(cur, "SELECT id, status FROM orders WHERE order_no = %s", (order_no,))
    if not order:
        raise NotFound(order_no)
    position = STATUSES.index(order["status"])
    if position == len(STATUSES) - 1:
        raise Invalid("もう発送済みです")
    cur.execute(
        "UPDATE orders SET status = %s, updated_at = %s WHERE id = %s",
        (STATUSES[position + 1], now(), order["id"]),
    )
    return STATUSES[position + 1]


def cancel(cur, order_no):
    """注文だけを消す。明細と添付の行は、外部キーの ON DELETE CASCADE で DB が消す"""
    cur.execute("DELETE FROM orders WHERE order_no = %s", (order_no,))
    if cur.rowcount == 0:
        raise NotFound(order_no)


def add_attachment(cur, order_no, stored_name, original_name, size):
    order = _one(cur, "SELECT id FROM orders WHERE order_no = %s", (order_no,))
    if not order:
        raise NotFound(order_no)
    cur.execute(
        "INSERT INTO attachments (order_id, stored_name, original_name, size, created_at) VALUES (%s, %s, %s, %s, %s)",
        (order["id"], stored_name, original_name, size, now()),
    )


def find_attachment(cur, stored_name):
    found = _one(cur, "SELECT stored_name, original_name FROM attachments WHERE stored_name = %s", (stored_name,))
    if not found:
        raise NotFound(stored_name)
    return found


def log_access(cur, path, status):
    cur.execute("INSERT INTO access_log (logged_at, path, status) VALUES (%s, %s, %s)", (now(), path[:200], status))


def summarize(cur, day):
    """1 日分の注文を数えて daily_summary に書く。同じ日に 2 回動かしても、結果は 1 行"""
    start = datetime.datetime.combine(day, datetime.time())
    end = start + datetime.timedelta(days=1)
    result = _one(
        cur,
        "SELECT COUNT(DISTINCT o.id) AS order_count, COALESCE(SUM(i.quantity * i.unit_price), 0) AS amount "
        "FROM orders o LEFT JOIN order_items i ON i.order_id = o.id WHERE o.created_at >= %s AND o.created_at < %s",
        (start, end),
    )
    count, amount = int(result["order_count"]), int(result["amount"])
    cur.execute("DELETE FROM daily_summary WHERE summary_date = %s", (day,))
    cur.execute(
        "INSERT INTO daily_summary (summary_date, order_count, amount, created_at) VALUES (%s, %s, %s, %s)",
        (day, count, amount, now()),
    )
    return count, amount
