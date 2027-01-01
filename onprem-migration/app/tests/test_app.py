"""アプリのテスト。MariaDB の代わりに SQLite を使うので、AWS も DB サーバーも要らない

  python -B -m unittest discover -s app/tests -t app
"""
import datetime
import io
import os
import re
import sqlite3
import tempfile
import unittest
from unittest import mock

from asagiri import config, db, nightly, seed, store

SCHEMA = os.path.join(os.path.dirname(__file__), "..", "asagiri", "schema.sql")
sqlite3.register_adapter(datetime.datetime, lambda v: v.isoformat(" "))
sqlite3.register_adapter(datetime.date, lambda v: v.isoformat())


def sqlite_schema():
    """MariaDB 用の schema.sql を、SQLite が読める形に直す"""
    with open(SCHEMA, encoding="utf-8") as f:
        sql = f.read()
    sql = sql.replace("INT NOT NULL AUTO_INCREMENT PRIMARY KEY", "INTEGER PRIMARY KEY AUTOINCREMENT")
    sql = re.sub(r"UNIQUE KEY \w+ ", "UNIQUE ", sql).replace(" ENGINE=InnoDB", "")
    return re.sub(r"^\s+KEY \w+ \(.*\),?\n", "", sql, flags=re.M).replace(",\n)", "\n)")


class Cursor(sqlite3.Cursor):
    def execute(self, sql, params=()):
        return super().execute(sql.replace("%s", "?"), params)

    def executemany(self, sql, params):
        return super().executemany(sql.replace("%s", "?"), params)


class Connection(sqlite3.Connection):
    def cursor(self):
        return super().cursor(Cursor)


class AppTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = temporary.name
        self.database = os.path.join(self.folder, "test.db")
        connection = self.connect()
        connection.executescript(sqlite_schema())
        with db.transaction(connection) as cur:
            seed.seed(cur, os.path.join(self.folder, "files"), datetime.date(2027, 1, 1))
        self.set_mode("normal")
        for patch in (mock.patch.object(db, "connect", lambda _: self.connect()),
                      mock.patch.object(config, "CONFIG_PATH", self.ini)):
            patch.start()
            self.addCleanup(patch.stop)
        from asagiri.web import app
        self.client = app.test_client()

    def connect(self):
        connection = sqlite3.connect(self.database, factory=Connection)
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def set_mode(self, mode):
        self.ini = os.path.join(self.folder, "app.ini")
        with open(self.ini, "w", encoding="utf-8") as f:
            f.write(f"[app]\nserver_label = テスト\nmode = {mode}\nfiles_dir = {self.folder}/files\n"
                    f"export_dir = {self.folder}/export\n[db]\nhost = localhost\n")
        config._cache["path"] = None

    def count(self, table):
        connection = self.connect()
        try:
            return connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        finally:
            connection.close()

    def test_seed_counts(self):
        self.assertEqual([self.count(t) for t in ("customers", "products", "orders", "attachments", "access_log", "daily_summary")],
                         [60, 8, 3000, 40, 20000, 30])

    def test_pages_open(self):
        top = self.client.get("/")
        self.assertEqual(top.status_code, 200)
        self.assertIn("テスト", top.text)
        order_no = re.search(r"/orders/([0-9a-f-]+)", top.text).group(1)
        self.assertEqual(self.client.get(f"/orders/{order_no}").status_code, 200)
        self.assertEqual(self.client.get("/orders/none").status_code, 404)
        self.assertEqual(self.count("access_log"), 20003)

    def test_order_life(self):
        created = self.client.post("/api/orders", json={"customer_id": 1, "items": [{"product_id": 1, "quantity": 2}, {"product_id": 2, "quantity": 1}]})
        self.assertEqual(created.status_code, 201)
        path = f"/api/orders/{created.json['order_no']}"
        self.assertEqual(self.client.get(path).json["items"], 2)
        self.assertEqual(self.client.post(path + "/advance").json["status"], "製作中")
        items = self.count("order_items")
        self.assertEqual(self.client.post(path + "/cancel").status_code, 200)
        self.assertEqual(self.client.get(path).status_code, 404)
        self.assertEqual(self.count("order_items"), items - 2)  # 明細は DB が自動で消す

    def test_bad_input(self):
        self.assertEqual(self.client.post("/orders", data={"customer_id": "x"}).status_code, 400)
        self.assertEqual(self.client.post("/orders", data={"customer_id": 1, "product_id": 1, "quantity": 0}).status_code, 400)
        self.assertEqual(self.count("orders"), 3000)

    def test_readonly_refuses_every_write(self):
        order_no = self.client.post("/api/orders", json={"customer_id": 1, "items": [{"product_id": 1, "quantity": 1}]}).json["order_no"]
        self.set_mode("readonly")
        logs = self.count("access_log")
        for path in ("/orders", f"/orders/{order_no}/advance", f"/orders/{order_no}/cancel", f"/orders/{order_no}/files",
                     "/api/orders", f"/api/orders/{order_no}/advance", f"/api/orders/{order_no}/cancel"):
            self.assertEqual(self.client.post(path).status_code, 503, path)
        self.assertIn("引っ越しの作業中", self.client.get("/").text)
        self.assertEqual(self.count("access_log"), logs)
        self.assertFalse(self.client.get("/api/status").json["writable"])
        self.assertIsNone(nightly.run(datetime.date(2026, 12, 31), config.load()))

    def test_unknown_mode_is_readonly(self):
        self.set_mode("nomal")
        self.assertFalse(self.client.get("/api/status").json["writable"])

    def test_attachment_round_trip(self):
        order_no = self.client.post("/api/orders", json={"customer_id": 1, "items": [{"product_id": 1, "quantity": 1}]}).json["order_no"]
        send = lambda name: self.client.post(f"/orders/{order_no}/files", data={"file": (io.BytesIO(b"hello"), name)})
        self.assertEqual(send("a.exe").status_code, 400)
        self.assertEqual(send("memo.txt").status_code, 302)
        link = re.search(r"/files/[0-9a-f]{24}\.txt", self.client.get(f"/orders/{order_no}").text).group(0)
        response = self.client.get(link)
        self.assertEqual(response.data, b"hello")
        response.close()
        self.assertEqual(self.client.get("/files/..%2Fapp.ini").status_code, 404)

    def test_nightly_twice(self):
        day = datetime.date(2026, 12, 20)
        path = nightly.run(day, config.load())
        self.assertTrue(os.path.exists(path))
        with mock.patch.object(store, "now", lambda: datetime.datetime(2027, 1, 1, 3)):
            nightly.run(day, config.load())
        self.assertEqual(self.count("daily_summary"), 30)


if __name__ == "__main__":
    unittest.main()
