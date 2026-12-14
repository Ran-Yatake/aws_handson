"""在庫サービス（inventory）: 在庫を DynamoDB で管理する。一番奥のサービス。

- GET  /stock    在庫の一覧
- POST /reserve  在庫を確保する（同じ注文 ID で 2 回呼ばれても 1 回分しか減らない = 冪等）

「DB の接続プール」をまねた入れ物（セマフォ）を持っていて、
わざと小さくする（db_pool_size）と、接続の取り合いで待ちやエラーが起きます（06 章）。
"""
import os
import threading
import time

import boto3
from botocore.exceptions import ClientError
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .common import fault_point, log, settings

router = APIRouter()
TABLE = os.environ.get("STOCK_TABLE", "chaos-drill-stock")
_ddb = None

# 架空の商品（実在の商品・ブランドとは関係ありません）
PRODUCTS = [
    {"sku": "MUG-01", "name": "ほしぞらマグカップ", "price": 1200},
    {"sku": "NOTE-02", "name": "流れ星ノート", "price": 450},
    {"sku": "LAMP-03", "name": "月あかりランプ", "price": 3800},
    {"sku": "PEN-04", "name": "すいせいボールペン", "price": 300},
    {"sku": "BAG-05", "name": "銀河トートバッグ", "price": 2200},
]
INITIAL_STOCK = 1_000_000


def ddb():
    global _ddb
    if _ddb is None:
        _ddb = boto3.client("dynamodb")
    return _ddb


# ------------------------------------------------------------
# DB の接続プールのまね: 同時に DB を使えるのは pool_size 本まで
# ------------------------------------------------------------
class FakePool:
    def __init__(self) -> None:
        self._size = 0
        self._sem = threading.Semaphore(0)
        self._lock = threading.Lock()

    def _resize(self, size: int) -> None:
        with self._lock:
            if size != self._size:
                self._sem = threading.Semaphore(max(1, size))
                self._size = size

    def acquire(self) -> threading.Semaphore:
        f = settings.fault()
        self._resize(int(f.get("db_pool_size", 10) or 10))
        sem = self._sem
        # 2 秒待っても空かなければ、あきらめる（本物の接続プールの「取得タイムアウト」）
        if not sem.acquire(timeout=2):
            log("WARN", "DB の接続プールが空きません（pool exhausted）", poolSize=self._size, waitedMs=2000)
            raise HTTPException(503, "DB の接続プールが空きません（pool exhausted）")
        hold = int(f.get("db_hold_ms", 0) or 0)
        if hold > 0:
            time.sleep(hold / 1000)  # 遅いクエリのまね（接続をつかんだまま待つ）
        return sem


pool = FakePool()


def seed() -> None:
    """在庫がなければ、商品を登録する（タスクの起動時に 1 回）"""
    for p in PRODUCTS:
        try:
            ddb().put_item(
                TableName=TABLE,
                Item={"pk": {"S": f"sku#{p['sku']}"}, "name": {"S": p["name"]}, "price": {"N": str(p["price"])},
                      "stock": {"N": str(INITIAL_STOCK)}},
                ConditionExpression="attribute_not_exists(pk)",
            )
        except ClientError as e:
            if e.response["Error"]["Code"] != "ConditionalCheckFailedException":
                log("WARN", "在庫の初期登録に失敗しました", error=str(e))


@router.get("/stock")
def stock():
    fault_point("inventory.stock")
    sem = pool.acquire()
    try:
        keys = [{"pk": {"S": f"sku#{p['sku']}"}} for p in PRODUCTS]
        res = ddb().batch_get_item(RequestItems={TABLE: {"Keys": keys}})
    finally:
        sem.release()
    items = {i["pk"]["S"]: i for i in res["Responses"].get(TABLE, [])}
    out = []
    for p in PRODUCTS:
        item = items.get(f"sku#{p['sku']}")
        out.append({**p, "stock": int(item["stock"]["N"]) if item else 0})
    return {"items": out}


class ReserveRequest(BaseModel):
    orderId: str = Field(min_length=1, max_length=64)
    sku: str
    quantity: int = Field(ge=1, le=10)


@router.post("/reserve")
def reserve(req: ReserveRequest):
    fault_point("inventory.reserve")
    if req.sku not in {p["sku"] for p in PRODUCTS}:
        raise HTTPException(404, f"商品がありません: {req.sku}")
    sem = pool.acquire()
    try:
        # 確保の記録（注文 ID ごと）と、在庫を減らすことを、1 つのトランザクションで行う。
        # 同じ注文 ID の記録がすでにあれば、全体が失敗する → 「もう確保済み」として成功を返す（冪等）
        ddb().transact_write_items(TransactItems=[
            {"Put": {
                "TableName": TABLE,
                "Item": {"pk": {"S": f"resv#{req.orderId}"}, "sku": {"S": req.sku},
                         "quantity": {"N": str(req.quantity)}, "ttl": {"N": str(int(time.time()) + 86400)}},
                "ConditionExpression": "attribute_not_exists(pk)",
            }},
            {"Update": {
                "TableName": TABLE,
                "Key": {"pk": {"S": f"sku#{req.sku}"}},
                "UpdateExpression": "SET stock = stock - :q",
                "ConditionExpression": "stock >= :q",
                "ExpressionAttributeValues": {":q": {"N": str(req.quantity)}},
            }},
        ])
        result = "reserved"
    except ClientError as e:
        reasons = [r.get("Code") for r in e.response.get("CancellationReasons", [])]
        if reasons and reasons[0] == "ConditionalCheckFailed":
            result = "already-reserved"  # リトライで 2 回目が来た
        elif len(reasons) > 1 and reasons[1] == "ConditionalCheckFailed":
            raise HTTPException(409, "在庫が足りません")
        else:
            raise
    finally:
        sem.release()
    log("INFO", "在庫を確保しました", orderId=req.orderId, sku=req.sku, quantity=req.quantity, result=result)
    return {"orderId": req.orderId, "result": result}
