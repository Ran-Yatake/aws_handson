"""注文サービス（orders）: 注文を受け、在庫サービスで在庫を確保してから、DynamoDB に保存する。

- POST /orders         注文する（在庫サービスの /reserve を呼ぶ）
- GET  /orders/recent  このタスクが受けた最近の注文
"""
import collections
import os
import time
import uuid

import boto3
from botocore.exceptions import ClientError
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from . import resilience
from .common import fault_point, log, settings
from .inventory import PRODUCTS

router = APIRouter()
TABLE = os.environ.get("ORDERS_TABLE", "chaos-drill-orders")
INVENTORY_URL = os.environ.get("INVENTORY_URL", "http://localhost:8000")
_ddb = None
_recent: collections.deque = collections.deque(maxlen=10)
PRICES = {p["sku"]: p["price"] for p in PRODUCTS}

# まとめ買いの割引（数量 → 割引率）。06 章の「バグ」はここに関係する
BULK_DISCOUNT = {1: 0.0, 2: 0.05}


def ddb():
    global _ddb
    if _ddb is None:
        _ddb = boto3.client("dynamodb")
    return _ddb


class OrderRequest(BaseModel):
    # 呼び出し元（storefront）が決めた注文 ID。リトライで同じ注文が 2 回来ても、二重に注文しない（冪等キー）
    orderId: str | None = Field(default=None, max_length=64)
    sku: str
    quantity: int = Field(ge=1, le=10)


def total_price(sku: str, quantity: int) -> int:
    if settings.fault().get("bug"):
        # ★ わざと入れたバグ: 3 個以上の割引率が表にないので KeyError になる
        rate = BULK_DISCOUNT[quantity]
    else:
        rate = BULK_DISCOUNT.get(quantity, 0.1)  # 3 個以上は 10% 引き
    return int(PRICES[sku] * quantity * (1 - rate))


@router.post("/orders")
def create_order(req: OrderRequest):
    fault_point("orders.create")
    if req.sku not in PRICES:
        raise HTTPException(404, f"商品がありません: {req.sku}")
    order_id = req.orderId or uuid.uuid4().hex[:12]
    try:
        resilience.call("inventory", "POST", f"{INVENTORY_URL}/reserve",
                        {"orderId": order_id, "sku": req.sku, "quantity": req.quantity})
    except resilience.DependencyError as e:
        if e.status == 409:
            raise HTTPException(409, "在庫が足りません")
        log("ERROR", "在庫を確保できませんでした", orderId=order_id, target=e.target, reason=e.reason)
        raise HTTPException(503, f"在庫の確保に失敗しました（{e.reason}）")
    total = total_price(req.sku, req.quantity)
    order = {"orderId": order_id, "sku": req.sku, "quantity": req.quantity, "total": total}
    try:
        ddb().put_item(TableName=TABLE, Item={
            "orderId": {"S": order_id}, "sku": {"S": req.sku}, "quantity": {"N": str(req.quantity)},
            "total": {"N": str(total)}, "createdAt": {"N": str(int(time.time()))},
            "ttl": {"N": str(int(time.time()) + 7 * 86400)},
        }, ConditionExpression="attribute_not_exists(orderId)")
    except ClientError as e:
        if e.response["Error"]["Code"] != "ConditionalCheckFailedException":
            raise
        log("INFO", "同じ注文がもう保存されていました（リトライ）", orderId=order_id)
        return {**order, "duplicate": True}
    _recent.appendleft(order)
    log("INFO", "注文を受け付けました", **order)
    return order


@router.get("/orders/recent")
def recent():
    fault_point("orders.recent")
    return {"items": list(_recent)}
