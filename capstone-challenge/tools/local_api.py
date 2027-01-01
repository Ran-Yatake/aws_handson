"""手元で動く練習用の API（AWS には接続しない・料金もかからない）

08 章の模範解答の Lambda（lambda/reservation_api/app.py）を、メモリーの中の小さなテーブルにつないで動かします。
受け入れテストや Web 画面が「正しい API」でどう動くかを、AWS に作る前に見るためのものです。

使い方:
  python local_api.py                  http://127.0.0.1:8080 で API と Web 画面（app/）を動かす
  python local_api.py --broken double  わざと二重予約する版（空席を見てから、少し後に書き込む）
  python local_api.py --broken leak    わざと名前を返してしまう版

★ 答えのコードを使っています。自分の設計が終わるまで、lambda/ の中身は開かないでください。
"""
import argparse
import importlib.util
import json
import os
import pathlib
import re
import sys
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

from botocore.exceptions import ClientError

sys.dont_write_bytecode = True
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from seed_seats import dynamodb_items, load  # noqa: E402

CONDITIONS = {  # 模範解答で使う条件式だけを知っている、小さな偽物の DynamoDB
    "attribute_not_exists(pk)": lambda old, v: old is None,
    "attribute_exists(pk)": lambda old, v: old is not None,
    "attribute_exists(pk) AND attribute_not_exists(reservationId)":
        lambda old, v: old is not None and "reservationId" not in old,
    "reservationId = :rid": lambda old, v: old is not None and old.get("reservationId") == v[":rid"],
}


class FakeDynamoDB:
    def __init__(self, broken: str):
        self.items = {(i["pk"], i["sk"]): i for i in dynamodb_items(load())}
        self.lock = threading.Lock()
        self.broken = broken

    def get_item(self, TableName, Key, ConsistentRead):
        with self.lock:
            item = self.items.get((Key["pk"], Key["sk"]))
            return {"Item": dict(item)} if item else {}

    def query(self, TableName, KeyConditionExpression, ExpressionAttributeValues, ConsistentRead):
        assert KeyConditionExpression == "pk = :pk"
        with self.lock:
            return {"Items": [dict(i) for (pk, _), i in sorted(self.items.items(), key=lambda x: x[0])
                              if pk == ExpressionAttributeValues[":pk"]]}

    def transact_write_items(self, TransactItems):
        if self.broken == "double":
            self._check(TransactItems)   # ① 空いているかを見る
            time.sleep(0.05)             # ② その間に、ほかの人も「空いている」と判断する
            with self.lock:
                self._write(TransactItems)   # ③ 確かめ直さずに書き込む → 二重予約
        else:
            with self.lock:              # 確認と書き込みの間に、だれも割り込めない
                self._check(TransactItems)
                self._write(TransactItems)

    def _check(self, actions):
        reasons = []
        for action in actions:
            (kind, a), = action.items()
            key = a["Item"] if kind == "Put" else a["Key"]
            old = self.items.get((key["pk"], key["sk"]))
            ok = CONDITIONS[a["ConditionExpression"]](old, a.get("ExpressionAttributeValues"))
            reasons.append({"Code": "None"} if ok else
                           {"Code": "ConditionalCheckFailed", **({"Item": old} if old else {})})
        if any(r["Code"] != "None" for r in reasons):
            raise ClientError({"Error": {"Code": "TransactionCanceledException", "Message": ""},
                               "CancellationReasons": reasons}, "TransactWriteItems")

    def _write(self, actions):
        for action in actions:
            (kind, a), = action.items()
            if kind == "Put":
                self.items[(a["Item"]["pk"], a["Item"]["sk"])] = dict(a["Item"])
                continue
            key = (a["Key"]["pk"], a["Key"]["sk"])
            if kind == "Delete":
                self.items.pop(key, None)
            elif a["UpdateExpression"] == "SET reservationId = :rid":
                self.items[key]["reservationId"] = a["ExpressionAttributeValues"][":rid"]
            elif a["UpdateExpression"] == "REMOVE reservationId":
                self.items[key].pop("reservationId", None)
            else:
                raise NotImplementedError(a["UpdateExpression"])


def load_lambda(broken: str):
    spec = importlib.util.spec_from_file_location("reservation_api", ROOT / "lambda" / "reservation_api" / "app.py")
    app = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(app)
    os.environ["TABLE_NAME"] = "local"
    os.environ["SLIP_QUEUE_URL"] = ""   # 手元では、受付票の係に送らない
    app._ddb = FakeDynamoDB(broken)
    if broken == "leak":
        safe = app.public_view
        app.public_view = lambda item: {**safe(item), "name": item["name"]}
    return app


class Handler(SimpleHTTPRequestHandler):
    app = None
    routes = []

    def api(self):
        path = self.path.split("?")[0]
        if not path.startswith(("/events", "/reservations")):
            return self.static() if self.command == "GET" else self.send_error(405)
        body = self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 100_000)).decode("utf-8", "replace")
        event = {"routeKey": "$default", "body": body,
                 "headers": {k.lower(): v for k, v in self.headers.items()}}
        for method, pattern, key in self.routes:
            if method == self.command and (m := pattern.fullmatch(path)):
                event |= {"routeKey": key, "pathParameters": m.groupdict()}
        res = self.app.handler(event, None)
        data = res["body"].encode("utf-8")
        self.send_response(res["statusCode"])
        for k, v in res["headers"].items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def static(self):
        if self.path.split("?")[0] == "/config.js":   # 手元では、同じ場所の API を使う
            data = b'window.APP_CONFIG = { apiBaseUrl: "", useIdempotencyKey: true };\n'
            self.send_response(200)
            self.send_header("Content-Type", "text/javascript; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        else:
            super().do_GET()

    do_GET = do_POST = do_DELETE = api

    def log_message(self, *args):
        pass


def main() -> None:
    p = argparse.ArgumentParser(description="手元で動く練習用の API")
    p.add_argument("--port", type=int, default=8080)
    p.add_argument("--broken", choices=["double", "leak"], default="", help="わざと壊れた版で動かす")
    a = p.parse_args()
    Handler.app = load_lambda(a.broken)
    for key in Handler.app.ROUTES:
        method, path = key.split(" ")
        Handler.routes.append((method, re.compile(re.sub(r"{(\w+)}", r"(?P<\1>[^/]+)", path)), key))
    server = ThreadingHTTPServer(("127.0.0.1", a.port), lambda *x: Handler(*x, directory=str(ROOT / "app")))
    print(f"http://127.0.0.1:{a.port} で動いています{'（わざと壊れた版: ' + a.broken + '）' if a.broken else ''}。止めるときは Ctrl + C")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("止めました。予約のデータは消えました。")


if __name__ == "__main__":
    main()
