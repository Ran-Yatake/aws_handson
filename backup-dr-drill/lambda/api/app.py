"""ミナモ予約の小さな予約 API（東京・大阪で同じコードを使う）。

ルート（API Gateway のプロキシ統合）:
    GET  /health                 生きているか（Route 53 のヘルスチェックが見る）
    GET  /reservations           予約の一覧（最大 100 件）
    POST /reservations           予約を 1 件作る
    GET  /reservations/{id}      予約を 1 件読む

環境変数:
    TABLE_NAME          予約のテーブル名
    SITE_ROLE           primary（東京）か dr（大阪）
    MAINTENANCE_PARAM   擬似障害のスイッチ（SSM パラメータ名。空なら使わない）
"""
import json
import os
import time
import uuid
from datetime import datetime, timezone
from decimal import Decimal

import boto3
from botocore.exceptions import ClientError

TABLE_NAME = os.environ.get("TABLE_NAME", "")
SITE_ROLE = os.environ.get("SITE_ROLE", "primary")
MAINTENANCE_PARAM = os.environ.get("MAINTENANCE_PARAM", "")
REGION = os.environ.get("AWS_REGION", "ap-northeast-1")

_ddb = boto3.resource("dynamodb")
_ddb_client = boto3.client("dynamodb")
_ssm = boto3.client("ssm")

# スイッチの値を毎回読むと遅く・高くなるので、5 秒だけ覚えておく
_CACHE = {"at": 0.0, "value": "off"}
CACHE_SECONDS = 5


def _maintenance_on() -> bool:
    if not MAINTENANCE_PARAM:
        return False
    now = time.time()
    if now - _CACHE["at"] > CACHE_SECONDS:
        try:
            value = _ssm.get_parameter(Name=MAINTENANCE_PARAM)["Parameter"]["Value"]
        except ClientError:
            value = "off"  # 読めないときは「平常」とみなす
        _CACHE.update(at=now, value=value.strip().lower())
    return _CACHE["value"] == "on"


def _json_default(o):
    if isinstance(o, Decimal):
        return int(o) if o == o.to_integral_value() else float(o)
    raise TypeError(type(o))


def _resp(status: int, body: dict) -> dict:
    return {
        "statusCode": status,
        "headers": {
            "Content-Type": "application/json; charset=utf-8",
            # 学習用：どこからでも呼べるようにしている（本番は自社のサイトの URL だけにする）
            "Access-Control-Allow-Origin": "*",
            "Cache-Control": "no-store",
            "X-Minamo-Site": f"{SITE_ROLE}:{REGION}",
        },
        "body": json.dumps(body, ensure_ascii=False, default=_json_default),
    }


def _table_ready() -> bool:
    """テーブルがあり、使える状態か。大阪では、リストアするまでテーブルがない。"""
    try:
        status = _ddb_client.describe_table(TableName=TABLE_NAME)["Table"]["TableStatus"]
        return status in ("ACTIVE", "UPDATING")
    except ClientError:
        return False


def health() -> dict:
    if _maintenance_on():
        return _resp(503, {"status": "maintenance", "site": SITE_ROLE, "region": REGION,
                           "message": "擬似障害のスイッチが on です（failover.py outage）"})
    if not _table_ready():
        return _resp(503, {"status": "no-data", "site": SITE_ROLE, "region": REGION,
                           "message": f"テーブル {TABLE_NAME} がまだありません（リストア待ち）"})
    return _resp(200, {"status": "ok", "site": SITE_ROLE, "region": REGION, "table": TABLE_NAME})


def list_reservations() -> dict:
    table = _ddb.Table(TABLE_NAME)
    res = table.scan(Limit=100)
    items = sorted(res.get("Items", []), key=lambda x: (x.get("date", ""), x.get("time", "")))
    return _resp(200, {"site": SITE_ROLE, "region": REGION, "count": len(items), "items": items})


def get_reservation(rid: str) -> dict:
    item = _ddb.Table(TABLE_NAME).get_item(Key={"id": rid}).get("Item")
    if not item:
        return _resp(404, {"message": f"予約 {rid} は見つかりません"})
    return _resp(200, item)


REQUIRED = ("shop", "date", "time", "guestName")


def create_reservation(body: str) -> dict:
    try:
        data = json.loads(body or "{}")
    except json.JSONDecodeError:
        return _resp(400, {"message": "JSON の形が正しくありません"})
    missing = [k for k in REQUIRED if not str(data.get(k, "")).strip()]
    if missing:
        return _resp(400, {"message": f"項目が足りません: {', '.join(missing)}"})
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    item = {
        "id": "R-" + uuid.uuid4().hex[:10].upper(),
        "shop": str(data["shop"])[:40],
        "date": str(data["date"])[:10],
        "time": str(data["time"])[:5],
        "guestName": str(data["guestName"])[:40],
        "people": int(data.get("people", 1) or 1),
        "status": "CONFIRMED",
        "createdAt": now,
        "updatedAt": now,
        "createdIn": REGION,  # どちらのリージョンで作られたか（07 章のフェイルバックで使う）
    }
    _ddb.Table(TABLE_NAME).put_item(Item=item)
    return _resp(201, item)


def handler(event, context):
    method = event.get("httpMethod", "GET")
    path = event.get("path", "/") or "/"
    params = event.get("pathParameters") or {}

    if path.rstrip("/") == "/health":
        return health()

    # 擬似障害：スイッチが on なら、すべての API を 503 にする
    if _maintenance_on():
        return _resp(503, {"message": "ただいまサービスを利用できません（擬似障害）", "site": SITE_ROLE})
    if not _table_ready():
        return _resp(503, {"message": "データの復旧中です。しばらくお待ちください", "site": SITE_ROLE})

    try:
        if path.rstrip("/") == "/reservations":
            if method == "GET":
                return list_reservations()
            if method == "POST":
                return create_reservation(event.get("body") or "")
        if path.startswith("/reservations/") and method == "GET":
            return get_reservation(params.get("id") or path.rsplit("/", 1)[-1])
    except ClientError as e:
        print(json.dumps({"level": "ERROR", "error": e.response["Error"]["Code"], "path": path}))
        return _resp(500, {"message": "内部エラー", "code": e.response["Error"]["Code"]})
    return _resp(404, {"message": "見つかりません"})
