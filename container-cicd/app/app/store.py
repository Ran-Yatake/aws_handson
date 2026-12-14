"""注文の保存先（Aurora PostgreSQL）。

- 接続先とユーザー名・パスワードは **環境変数** で受け取る（ECS がタスク定義から注入する）。
- リクエストのたびに接続して、終わったら閉じる（接続を持ち続けないので、Aurora が自動で一時停止できる）。
- テーブルは最初に使うときに作る（CREATE TABLE IF NOT EXISTS + アドバイザリーロック）。
- STORE=memory のときは、DB を使わずメモリに保存する（テストとローカルでの確認用）。
"""
import os
import threading
import time
from datetime import datetime, timezone

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS orders (
    id          BIGSERIAL PRIMARY KEY,
    ticket_no   INTEGER     NOT NULL,
    item_id     TEXT        NOT NULL,
    quantity    INTEGER     NOT NULL,
    total_yen   INTEGER     NOT NULL,
    status      TEXT        NOT NULL DEFAULT 'COOKING',
    taken_by    TEXT        NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS orders_status_idx ON orders (status, ticket_no);
"""

# 2 つ以上のタスクが同時に CREATE TABLE しないように使うロックの番号（任意の数）
MIGRATION_LOCK_ID = 20261209

STATUSES = ("COOKING", "READY", "PICKED_UP")


class MemoryStore:
    """メモリに保存する（テスト・ローカル用）。コンテナを止めると消える。"""

    def __init__(self) -> None:
        self._orders: list[dict] = []
        self._lock = threading.Lock()

    def ping(self) -> bool:
        return True

    def next_ticket_from_db(self) -> int:
        with self._lock:
            return max([o["ticket_no"] for o in self._orders], default=0) + 1

    def add_order(self, ticket_no: int, item_id: str, quantity: int, total_yen: int, taken_by: str) -> dict:
        with self._lock:
            order = {
                "id": len(self._orders) + 1,
                "ticket_no": ticket_no,
                "item_id": item_id,
                "quantity": quantity,
                "total_yen": total_yen,
                "status": "COOKING",
                "taken_by": taken_by,
                "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            }
            self._orders.append(order)
            return dict(order)

    def list_active(self) -> list[dict]:
        with self._lock:
            return [dict(o) for o in self._orders if o["status"] in ("COOKING", "READY")]

    def set_status(self, order_id: int, status: str) -> bool:
        with self._lock:
            for o in self._orders:
                if o["id"] == order_id:
                    o["status"] = status
                    return True
        return False

    def count_today(self) -> int:
        with self._lock:
            return len(self._orders)


class PostgresStore:
    """Aurora PostgreSQL に保存する。"""

    def __init__(self) -> None:
        self._conninfo = {
            "host": os.environ.get("DB_HOST", "localhost"),
            "port": int(os.environ.get("DB_PORT", "5432")),
            "dbname": os.environ.get("DB_NAME", "mogiten"),
            "user": os.environ.get("DB_USER", "app"),
            "password": os.environ.get("DB_PASSWORD", ""),
            # Aurora の自動一時停止から再開するまで 15 秒ほどかかることがあるので長めにする
            "connect_timeout": 30,
            "sslmode": "require",
        }
        self._schema_ready = False
        self._schema_lock = threading.Lock()

    def _connect(self):
        import psycopg  # STORE=memory のときは読み込まない

        last_error: Exception | None = None
        for attempt in range(3):  # 再開の直後は失敗することがあるので、3 回まで試す
            try:
                return psycopg.connect(**self._conninfo, autocommit=True)
            except psycopg.OperationalError as e:
                last_error = e
                time.sleep(1 + attempt)
        raise last_error  # type: ignore[misc]

    def _ensure_schema(self) -> None:
        # マイグレーション（テーブル作成）: 最初に DB を使うときに 1 回だけ行う
        if self._schema_ready:
            return
        with self._schema_lock:
            if self._schema_ready:
                return
            with self._connect() as conn:
                conn.execute("SELECT pg_advisory_lock(%s)", (MIGRATION_LOCK_ID,))
                try:
                    conn.execute(SCHEMA_SQL)
                finally:
                    conn.execute("SELECT pg_advisory_unlock(%s)", (MIGRATION_LOCK_ID,))
            self._schema_ready = True

    def ping(self) -> bool:
        with self._connect() as conn:
            conn.execute("SELECT 1")
        return True

    def next_ticket_from_db(self) -> int:
        # キャッシュ（Valkey）が使えないときの予備の番号の決め方
        self._ensure_schema()
        with self._connect() as conn:
            row = conn.execute("SELECT COALESCE(MAX(ticket_no), 0) + 1 FROM orders").fetchone()
            return int(row[0])

    def add_order(self, ticket_no: int, item_id: str, quantity: int, total_yen: int, taken_by: str) -> dict:
        self._ensure_schema()
        with self._connect() as conn:
            row = conn.execute(
                """
                INSERT INTO orders (ticket_no, item_id, quantity, total_yen, taken_by)
                VALUES (%s, %s, %s, %s, %s)
                RETURNING id, ticket_no, item_id, quantity, total_yen, status, taken_by, created_at
                """,
                (ticket_no, item_id, quantity, total_yen, taken_by),
            ).fetchone()
        return _row_to_dict(row)

    def list_active(self) -> list[dict]:
        self._ensure_schema()
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, ticket_no, item_id, quantity, total_yen, status, taken_by, created_at
                FROM orders WHERE status IN ('COOKING', 'READY')
                ORDER BY ticket_no LIMIT 100
                """
            ).fetchall()
        return [_row_to_dict(r) for r in rows]

    def set_status(self, order_id: int, status: str) -> bool:
        self._ensure_schema()
        with self._connect() as conn:
            cur = conn.execute("UPDATE orders SET status = %s WHERE id = %s", (status, order_id))
            return cur.rowcount == 1

    def count_today(self) -> int:
        self._ensure_schema()
        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) FROM orders WHERE created_at >= date_trunc('day', now())").fetchone()
            return int(row[0])


def _row_to_dict(row) -> dict:
    keys = ("id", "ticket_no", "item_id", "quantity", "total_yen", "status", "taken_by", "created_at")
    d = dict(zip(keys, row))
    if isinstance(d["created_at"], datetime):
        d["created_at"] = d["created_at"].isoformat(timespec="seconds")
    return d


def create_store():
    if os.environ.get("STORE", "postgres") == "memory":
        return MemoryStore()
    return PostgresStore()
