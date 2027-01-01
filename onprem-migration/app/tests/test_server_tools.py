"""サーバーで動く道具のテスト。SQLite・まねのクライアント・自分の PC の中だけの Web サーバーを使う

  python -B -m unittest discover -s app/tests -t app
"""
import contextlib
import datetime
import decimal
import hashlib
import io
import json
import os
import random
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

APP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path[:0] = [os.path.join(APP, "migration"), os.path.join(APP, "office")]

from asagiri import ctl, sync_config
from tests import test_app

import changes
import compare
import files
import prepare_target
import probe
import shared
import traffic

PASSWORD = "dummy-for-test"


def quiet(function, *args, **kwargs):
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        result = function(*args, **kwargs)
    return result, buffer.getvalue()


def temporary_folder(test):
    folder = tempfile.TemporaryDirectory()
    test.addCleanup(folder.cleanup)
    return folder.name


class FakeSsm:
    """Parameter Store のまね"""

    class exceptions:
        class ParameterNotFound(Exception):
            pass

    def __init__(self, values):
        self.values = values

    def get_parameter(self, Name):
        if Name not in self.values:
            raise self.exceptions.ParameterNotFound(Name)
        return {"Parameter": {"Value": self.values[Name]}}

    def get_paginator(self, _):
        found = [{"Name": k, "Value": v} for k, v in self.values.items()]
        pages = [{"Parameters": found[:3]}, {"Parameters": found[3:]}]
        return mock.Mock(paginate=lambda Path: [{"Parameters": [p for p in page["Parameters"] if p["Name"].startswith(Path)]} for page in pages])


class FakeSecrets:
    def get_secret_value(self, SecretId):
        return {"SecretString": json.dumps({"username": f"user-of-{SecretId}", "password": PASSWORD})}


class LocalDatabase(compare.Database):
    """compare.py の読む部分だけを、SQLite 用に置きかえる"""

    def _all(self, sql):
        return self.connection.execute(sql).fetchall()

    def tables(self):
        return {r[0] for r in self._all("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")}

    def columns(self, table):
        return [r[1] for r in self._all(f"PRAGMA table_info({table})")]

    def primary_key(self, table):
        return [r[1] for r in self._all(f"PRAGMA table_info({table})") if r[5]]

    def objects(self):
        return {(t, f"{t} の外部キー {r[3]}（削除時 {r[6]}）") for t in self.tables() for r in self._all(f"PRAGMA foreign_key_list({t})")}

    def rows(self, table, columns, order_by):
        yield from self.connection.execute(f"SELECT {', '.join(columns)} FROM {table}" + (f" ORDER BY {', '.join(order_by)}" if order_by else ""))


class CompareTest(unittest.TestCase):
    def database(self):
        connection = sqlite3.connect(":memory:")
        self.addCleanup(connection.close)
        connection.executescript(test_app.sqlite_schema() + """
            INSERT INTO customers VALUES (1, 'C1', '川上の家具店', '川上');
            INSERT INTO products VALUES (1, 'CH-01', '丸いす', 12000);
            INSERT INTO orders VALUES (1, 'a', 1, '受付', '', '2027-01-01 09:00:00', '2027-01-01 09:00:00');
            INSERT INTO orders VALUES (2, 'b', 1, '受付', '🎁', '2027-01-01 09:00:00', '2027-01-01 09:00:00');
            INSERT INTO order_items VALUES (1, 1, 1, 2, 12000), (2, 2, 1, 1, 12000);
            INSERT INTO access_log VALUES ('2027-01-01 09:00:00', '/', 200), ('2027-01-01 09:00:01', '/', 200);""")
        return LocalDatabase(connection)

    def setUp(self):
        self.source, self.target = self.database(), self.database()

    def test_same(self):
        self.target.connection.execute("DROP TABLE orders_2019_bak")  # 捨てると決めた表は、なくてよい
        code, text = quiet(compare.run, self.source, self.target)
        self.assertEqual(code, 0, text)
        self.assertIn("○ order_items: 移行元 2 行 / 移行先 2 行  [1 行ずつ]", text)
        self.assertIn("○ access_log: 移行元 2 行 / 移行先 2 行  [合計（主キーなし）]", text)
        self.assertNotIn("orders_2019_bak", text)

    def test_every_kind_of_difference(self):
        self.target.connection.executescript("""
            DELETE FROM orders WHERE id = 1; UPDATE orders SET memo = 'x' WHERE id = 2;
            INSERT INTO order_items VALUES (9, 2, 1, 1, 1);
            DELETE FROM access_log WHERE rowid = 2; INSERT INTO access_log VALUES ('2027-01-01 09:00:02', '/', 200);
            DROP TABLE daily_summary;""")
        code, text = quiet(compare.run, self.source, self.target)
        self.assertEqual(code, 1)
        for expected in ("移行先にない: 1", "中身が違う: 2", "移行元にない: 9", "× access_log", "× daily_summary: 移行先に表がありません"):
            self.assertIn(expected, text)

    def test_missing_foreign_key(self):
        self.target.connection.executescript("DROP TABLE attachments; CREATE TABLE attachments (id INTEGER PRIMARY KEY, order_id, stored_name, original_name, size, created_at);")
        code, text = quiet(compare.run, self.source, self.target)
        self.assertEqual(code, 1)
        self.assertIn("× 移行先にない: attachments の外部キー", text)

    def test_invisible_foreign_keys_are_not_a_match(self):
        with mock.patch.object(self.source, "objects", return_value=set()):
            code, text = quiet(compare.run, self.source, self.target)
        self.assertEqual(code, 1)
        self.assertIn("1 つも見えません", text)

    def test_one_table_and_show(self):
        self.target.connection.execute("DELETE FROM order_items")
        code, text = quiet(compare.run, self.source, self.target, "order_items", 1)
        self.assertEqual(code, 1)
        self.assertIn("ほか 1 行", text)
        self.assertEqual(quiet(compare.run, self.source, self.target, "none")[0], 2)

    def test_empty_source_is_not_a_match(self):
        empty = sqlite3.connect(":memory:")
        self.addCleanup(empty.close)
        self.assertEqual(quiet(compare.run, LocalDatabase(empty), self.target)[0], 2)

    def test_normalize(self):
        kinds = [None, "", 0, "0", b"0", 0.5, decimal.Decimal("0.5"), datetime.date(2027, 1, 1), datetime.timedelta(seconds=1)]
        self.assertEqual(len({compare.normalize(v) for v in kinds}), len(kinds))
        self.assertEqual(compare.normalize(decimal.Decimal("1.50")), compare.normalize(decimal.Decimal("1.5")))
        self.assertNotEqual(compare.row_hash(("ab", "c")), compare.row_hash(("a", "bc")))

    def test_cannot_connect_returns_2(self):
        with mock.patch.object(compare, "connect_all", side_effect=OSError("timeout")):
            code, text = quiet(compare.main, [])
        self.assertEqual(code, 2)
        self.assertIn("比べられませんでした", text)


class ChangesTest(unittest.TestCase):
    database, setUp = CompareTest.database, CompareTest.setUp

    def test_lists_only_what_happened_after_the_switch(self):
        code, text = quiet(changes.run, self.source, self.target)
        self.assertEqual(code, 0)
        self.assertIn("変更はありません", text)
        self.target.connection.executescript("""
            INSERT INTO orders VALUES (3, 'c', 1, '受付', '急ぎ', '2027-01-02 09:00:00', '2027-01-02 09:00:00');
            INSERT INTO order_items VALUES (3, 3, 1, 4, 12000);
            INSERT INTO attachments VALUES (1, 3, 'abc.txt', '寸法.txt', 10, '2027-01-02 09:00:00');
            UPDATE orders SET status = '製作中' WHERE id = 2; DELETE FROM orders WHERE id = 1; DELETE FROM order_items WHERE order_id = 1;""")
        code, text = quiet(changes.run, self.source, self.target)
        self.assertEqual(code, 0)
        for expected in ("新しい注文 1 件 / 変わった注文 1 件 / 取り消された注文 1 件", "川上の家具店", "丸いす × 4", "寸法.txt", "files/abc.txt",
                         "状態: 受付 → 製作中", "急ぎ"):
            self.assertIn(expected, text)
        self.assertNotIn("メモ: 🎁", text)  # 変わっていない項目は出さない


class FakeS3:
    def __init__(self):
        self.objects = {}

    def get_paginator(self, _):
        contents = [{"Key": k, "Size": len(v)} for k, v in self.objects.items()]
        return mock.Mock(paginate=lambda Bucket, Prefix: [{"Contents": contents[:1]}, {"Contents": contents[1:]}, {}])

    def put_object(self, Bucket, Key, Body, ChecksumAlgorithm):
        self.objects[Key] = Body.read()

    def get_object(self, Bucket, Key):
        return {"Body": mock.Mock(iter_chunks=lambda size: iter([self.objects[Key]]))}


class FilesTest(unittest.TestCase):
    def test_copy_and_check(self):
        folder, s3 = temporary_folder(self), FakeS3()
        for name, data in (("a.txt", b"aaa"), ("b.txt", b"bbb"), ("empty.txt", b"")):
            with open(os.path.join(folder, name), "wb") as f:
                f.write(data)
        self.assertIn("3 個を写しました", quiet(files.copy, s3, "b", folder)[1])
        self.assertIn("0 個を写しました", quiet(files.copy, s3, "b", folder)[1])
        code, text = quiet(files.check, s3, "b", folder)
        self.assertEqual(code, 0, text)
        self.assertIn("一致しました", text)

        s3.objects["files/a.txt"] = b"xxx"  # 大きさは同じで、中身が違う
        s3.objects["files/other.txt"] = b"?"
        del s3.objects["files/b.txt"]
        code, text = quiet(files.check, s3, "b", folder)
        self.assertEqual(code, 1)
        for expected in ("中身が違う: a.txt", "S3 にない: b.txt", "古いサーバーにない: other.txt"):
            self.assertIn(expected, text)
        del s3.objects["files/other.txt"]
        quiet(files.copy, s3, "b", folder, everything=True)
        self.assertEqual(quiet(files.check, s3, "b", folder)[0], 0)

    def test_unknown_command(self):
        with self.assertRaises(SystemExit):
            files.main(["delete"])


class SyncConfigTest(unittest.TestCase):
    def parameters(self):
        return {sync_config.PREFIX + k: f"value-of-{k}" for k in sync_config.KEYS}

    def test_build_and_write(self):
        parser = sync_config.build(FakeSsm(self.parameters()), FakeSecrets())
        self.assertEqual(parser["app"]["mode"], "value-of-mode")
        self.assertEqual(parser["db"]["user"], "user-of-value-of-db-secret-id")
        folder = temporary_folder(self)
        path = os.path.join(folder, "app.ini")
        sync_config.write(parser, path, protect=lambda *_: None)
        self.assertEqual(os.listdir(folder), ["app.ini"])
        from asagiri import config
        self.assertEqual(config.load(path)["db"]["password"], PASSWORD)

    def test_failed_write_keeps_old_file(self):
        folder = temporary_folder(self)
        path = os.path.join(folder, "app.ini")
        with open(path, "w", encoding="utf-8") as f:
            f.write("old")
        with self.assertRaises(KeyError):
            sync_config.write(sync_config.build(FakeSsm(self.parameters()), FakeSecrets()), path, protect=mock.Mock(side_effect=KeyError("asagiri")))
        self.assertEqual(os.listdir(folder), ["app.ini"])
        with open(path, encoding="utf-8") as f:
            self.assertEqual(f.read(), "old")

    def test_missing_setting_is_named(self):
        values = self.parameters()
        del values[sync_config.PREFIX + "db-host"]
        with self.assertRaises(SystemExit) as caught:
            sync_config.build(FakeSsm(values), FakeSecrets())
        self.assertIn("db-host", str(caught.exception))


class CtlTest(unittest.TestCase):
    def setUp(self):
        folder = temporary_folder(self)
        self.ini = os.path.join(folder, "app.ini")
        self.cron = os.path.join(folder, "cron")
        with open(self.ini, "w", encoding="utf-8") as f:
            f.write("[app]\nserver_label = 古い\nmode = normal\n\n[db]\nhost = localhost\npassword = a=b\n")
        with open(os.path.join(folder, "kind"), "w", encoding="utf-8") as f:
            f.write("old\n")
        self.calls = []
        for name, value in (("OLD_INI", self.ini), ("CRON_FILE", self.cron), ("KIND_FILE", os.path.join(folder, "kind")), ("mysql", self.mysql)):
            patch = mock.patch.object(ctl, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def mysql(self, sql):
        with open(self.ini, encoding="utf-8") as f:
            self.calls.append((sql, "mode = normal" in f.read()))
        return "1"

    def test_order_of_stopping_and_starting(self):
        _, text = quiet(ctl.main, "readonly")
        self.assertIn("アプリの状態 : readonly", text)
        quiet(ctl.main, "normal")
        changes = [c for c in self.calls if c[0].startswith("SET")]
        self.assertEqual(changes, [("SET GLOBAL read_only = ON", False), ("SET GLOBAL read_only = OFF", False)])
        with open(self.ini, encoding="utf-8") as f:
            self.assertIn("password = a=b\n", f.read())

    def test_batch(self):
        quiet(ctl.main, "batch-on")
        with open(self.cron, encoding="utf-8") as f:
            self.assertIn(f"0 2 * * * asagiri ASAGIRI_CONFIG={self.ini} ", f.read())
        quiet(ctl.main, "batch-off")
        quiet(ctl.main, "batch-off")
        self.assertFalse(os.path.exists(self.cron))

    def test_new_server_changes_parameter_then_restarts(self):
        fake = mock.Mock()
        opened = os.path.join(temporary_folder(self), "opened")
        self.assertEqual(ctl.OPENED_FILE, shared.OPENED_FILE)
        with mock.patch.dict(sys.modules, boto3=fake), mock.patch.object(ctl.subprocess, "run") as run, \
                mock.patch.object(ctl, "OPENED_FILE", opened):
            ctl.set_mode_new("readonly")
            self.assertFalse(os.path.exists(opened))
            fake.reset_mock()
            ctl.set_mode_new("normal")
            self.assertTrue(os.path.exists(opened))
        fake.client.return_value.put_parameter.assert_called_once_with(Name="/onprem-migration/app/mode", Value="normal", Overwrite=True)
        self.assertEqual(run.call_args.args[0], ["systemctl", "restart", "asagiri"])

    def test_unknown_command_changes_nothing(self):
        with self.assertRaises(SystemExit):
            ctl.main("read-only")
        self.assertEqual(self.calls, [])


class FakeCursor:
    """RDS の代わり。実行した SQL を覚え、表の数だけを返す"""

    def __init__(self, tables=0):
        self.executed, self.tables = [], tables

    def execute(self, sql, values=None):
        self.executed.append(sql % tuple(f"'{v}'" for v in values) if values is not None else sql)

    def fetchone(self):
        return (self.tables,)


DUMP = "CREATE TABLE `orders` (\n  `id` int\n) ENGINE=InnoDB AUTO_INCREMENT=3001 DEFAULT CHARSET=utf8mb4;\nCREATE TABLE `products` (\n  `id` int\n);\n"


class PrepareTargetTest(unittest.TestCase):
    app, dms = ({"username": u, "password": PASSWORD} for u in ("asagiri_app", "dms_target"))

    def prepare(self, cursor, load=lambda sql: None, **options):
        return quiet(prepare_target.prepare, cursor, self.app, self.dms, lambda: DUMP, load, **options)

    def test_first_time(self):
        cursor, loaded = FakeCursor(), []
        code, text = self.prepare(cursor, loaded.append)
        self.assertEqual(code, 0)
        self.assertIn("表の数: 2", text)
        self.assertNotIn(PASSWORD, text)
        self.assertNotIn("AUTO_INCREMENT=", loaded[0])
        self.assertIn("GRANT SELECT, INSERT, UPDATE, DELETE ON asagiri.* TO 'asagiri_app'@'10.60.%'", cursor.executed)
        self.assertTrue(any("ON awsdms_control.* TO 'dms_target'@'10.60.%'" in s for s in cursor.executed))
        self.assertFalse(any(s.startswith("DROP") for s in cursor.executed))

    def test_second_time_keeps_data(self):
        cursor, load = FakeCursor(tables=7), mock.Mock()
        self.assertEqual(self.prepare(cursor, load)[0], 0)
        load.assert_not_called()
        self.assertFalse(any(s.startswith("DROP") for s in cursor.executed))

    def test_recreate(self):
        cursor, load = FakeCursor(tables=7), mock.Mock()
        self.prepare(cursor, load, recreate=True)
        self.assertEqual(cursor.executed[-2:], [prepare_target.DROP_DATABASE, prepare_target.CREATE_DATABASE])
        load.assert_called_once()

    def test_failed_load_is_cleaned_up(self):
        cursor = FakeCursor()
        with self.assertRaises(subprocess.CalledProcessError):
            self.prepare(cursor, mock.Mock(side_effect=subprocess.CalledProcessError(1, ["mariadb"])))
        self.assertEqual(cursor.executed[-2:], [prepare_target.DROP_DATABASE, prepare_target.CREATE_DATABASE])

    def test_password_is_not_in_arguments(self):
        with mock.patch.object(prepare_target.subprocess, "run") as run:
            prepare_target.dump_schema({"username": "dms_source", "password": PASSWORD})
        self.assertNotIn(PASSWORD, " ".join(run.call_args.args[0]))
        self.assertEqual(run.call_args.kwargs["env"]["MYSQL_PWD"], PASSWORD)
        self.assertIn("--ignore-table=asagiri.orders_2019_bak", run.call_args.args[0])

    def test_recreate_is_refused_after_cutover(self):
        ssm = FakeSsm({"/onprem-migration/app/mode": "normal"})
        with mock.patch.dict(sys.modules, boto3=mock.Mock(client=lambda _: ssm)), self.assertRaises(SystemExit) as caught:
            prepare_target.main(["--recreate"])
        self.assertIn("作り直しません", str(caught.exception))

    def test_recreate_is_refused_when_orders_may_exist_only_here(self):
        """切り替えのあと、readonly に戻してあっても断る。--discard-new-orders を付けたときだけ先へ進む"""
        ssm = FakeSsm({"/onprem-migration/app/mode": "readonly"})
        opened = os.path.join(temporary_folder(self), "opened")
        with mock.patch.dict(sys.modules, boto3=mock.Mock(client=lambda _: ssm)), mock.patch.object(shared, "OPENED_FILE", opened), \
                mock.patch.object(shared, "secret", side_effect=RuntimeError("先へ進んだ")):
            ssm.values["/onprem-migration/app/db-host"] = ssm.values["/onprem-migration/target/master-secret-id"] = "x"
            with self.assertRaises(RuntimeError):  # まだ書き込みを始めていなければ、作り直せる
                prepare_target.main(["--recreate"])
            with open(opened, "w", encoding="utf-8"):
                pass
            with self.assertRaises(SystemExit) as caught:
                prepare_target.main(["--recreate"])
            self.assertIn("作り直しません", str(caught.exception))
            with self.assertRaises(RuntimeError):
                prepare_target.main(["--recreate", "--discard-new-orders"])

    def test_source_ca(self):
        path = os.path.join(temporary_folder(self), "ca.crt")
        with self.assertRaises(SystemExit):
            shared.save_source_ca(FakeSsm({}), path)
        shared.save_source_ca(FakeSsm({"/onprem-migration/source/ca-cert": "CERT\n\n"}), path)
        with open(path, "rb") as f:
            self.assertEqual(f.read(), b"CERT\n")


class OfficeTest(test_app.AppTest):
    """本物のアプリを自分の PC の中で動かして、社内 PC の道具でさわる"""

    def setUp(self):
        super().setUp()
        import logging
        from werkzeug.serving import make_server
        from asagiri.web import app

        logging.getLogger("werkzeug").setLevel(logging.ERROR)
        server = make_server("127.0.0.1", 0, app, threaded=True)
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.base = f"http://127.0.0.1:{server.server_port}"

    def test_probe_look(self):
        self.assertEqual(probe.look(self.base + "/api/status"), ("テスト", True))
        self.set_mode("readonly")
        self.assertEqual(probe.look(self.base + "/api/status"), ("テスト", False))
        self.assertEqual(probe.look("http://127.0.0.1:1/", timeout=1), ("つながらない", False))

    def test_traffic_and_check(self):
        ledger, rnd = {}, random.Random(1)
        codes = {traffic.step(self.base, ledger, rnd)[1] for _ in range(60)}
        self.assertLessEqual(codes, {200, 201, 400})
        self.assertIn("消した", ledger.values())
        code, text = quiet(traffic.check, self.base, ledger)
        self.assertEqual(code, 0, text)

        lost = next(n for n, state in ledger.items() if state == "ある")
        self.client.post(f"/api/orders/{lost}/cancel")
        self.assertIn(f"消えている: {lost}", quiet(traffic.check, self.base, ledger)[1])

    def test_no_cancel(self):
        ledger, rnd = {}, random.Random(1)
        actions = {traffic.step(self.base, ledger, rnd, cancel=False)[0] for _ in range(60)}
        self.assertEqual(actions, {"状態を進める", "新しい注文"})

    def test_refused_while_readonly(self):
        self.set_mode("readonly")
        ledger = {}
        self.assertEqual(traffic.step(self.base, ledger, random.Random(1))[1], 503)
        self.assertEqual(ledger, {})

    def test_check_does_not_pass_when_it_cannot_look(self):
        self.assertEqual(quiet(traffic.check, "http://127.0.0.1:1", {"x": "ある"})[0], 1)
        self.assertEqual(quiet(traffic.check, self.base, {})[0], 1)

    def test_ledger_round_trip(self):
        path = os.path.join(self.folder, "ledger.json")
        self.assertEqual(traffic.load(path), {})
        traffic.save(path, {"a": "ある"})
        self.assertEqual(traffic.load(path), {"a": "ある"})


# AppTest から受けついだテストは test_app.py で動くので、ここでは動かさない
for _name in [n for n in dir(test_app.AppTest) if n.startswith("test_")]:
    setattr(OfficeTest, _name, None)


class RecorderTest(unittest.TestCase):
    def test_outage(self):
        lines, start = [], datetime.datetime(2027, 1, 1, 9)
        recorder = probe.Recorder(lines.append)
        for second, server, writable in ((0, "古い", True), (10, "古い", False), (11, "古い", False), (100, "新しい", False), (160, "新しい", True)):
            recorder.add(start + datetime.timedelta(seconds=second), server, writable)
        self.assertEqual(recorder.finish(start + datetime.timedelta(seconds=170)), 150)
        self.assertEqual(len([line for line in lines if "書き込めない" in line]), 2)
        self.assertIn("150 秒（2.5 分）", lines[-1])

    def test_finish_while_down(self):
        recorder, start = probe.Recorder(lambda _: None), datetime.datetime(2027, 1, 1, 9)
        recorder.add(start, "つながらない", False)
        self.assertEqual(recorder.finish(start + datetime.timedelta(seconds=5)), 5)


if __name__ == "__main__":
    unittest.main()
