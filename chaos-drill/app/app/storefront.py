"""お店の入り口（storefront）: ブラウザと ALB から呼ばれる、いちばん手前のサービス。

- GET  /                   お店の画面（HTML）
- GET  /api/products       商品と在庫（在庫サービスを呼ぶ）
- POST /api/orders         注文（注文サービスを呼ぶ）
- GET  /api/orders/recent  最近の注文（注文サービスを呼ぶ）
"""
import os
import pathlib
import time
import uuid

from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from . import resilience
from .common import fault_point, log, settings
from .inventory import PRODUCTS

router = APIRouter()
ORDERS_URL = os.environ.get("ORDERS_URL", "http://localhost:8000")
INVENTORY_URL = os.environ.get("INVENTORY_URL", "http://localhost:8000")
INDEX_HTML = (pathlib.Path(__file__).parent / "static" / "index.html").read_text(encoding="utf-8")

# 在庫の答えを、最後に成功したときの分だけ覚えておく（フォールバック用）
_last_stock: dict = {"items": None, "at": 0.0}


@router.get("/", response_class=HTMLResponse)
def index():
    return INDEX_HTML


@router.get("/api/products")
def products():
    fault_point("storefront.products")
    try:
        data = resilience.call("inventory", "GET", f"{INVENTORY_URL}/stock")
        _last_stock.update(items=data["items"], at=time.time())
        return {"items": data["items"], "degraded": False}
    except resilience.DependencyError as e:
        if settings.res().get("fallback"):
            # ★ フォールバック: 在庫が分からなくても、商品の一覧は出す（在庫は「確認中」）
            log("WARN", "在庫サービスが使えないので、フォールバックで答えます", reason=e.reason)
            items = _last_stock["items"] or [{**p, "stock": None} for p in PRODUCTS]
            return {"items": [{**i, "stock": None} for i in items], "degraded": True,
                    "message": "在庫を確認できません（在庫は「確認中」と表示しています）"}
        log("ERROR", "在庫サービスの呼び出しに失敗しました", target=e.target, reason=e.reason)
        raise HTTPException(502, f"在庫サービスの呼び出しに失敗しました（{e.reason}）")


class OrderRequest(BaseModel):
    sku: str
    quantity: int = Field(ge=1, le=10)


@router.post("/api/orders")
def create_order(req: OrderRequest):
    fault_point("storefront.order")
    try:
        # 注文 ID はここで決めて渡す（リトライしても、同じ注文として扱われる）
        body = {"orderId": uuid.uuid4().hex[:12], **req.model_dump()}
        return resilience.call("orders", "POST", f"{ORDERS_URL}/orders", body)
    except resilience.DependencyError as e:
        if e.status == 409:
            raise HTTPException(409, "在庫が足りません")
        log("ERROR", "注文サービスの呼び出しに失敗しました", target=e.target, reason=e.reason)
        status = 503 if "circuit open" in e.reason else 502
        raise HTTPException(status, f"ただいま注文を受け付けられません（{e.reason}）")


@router.get("/api/orders/recent")
def recent_orders():
    fault_point("storefront.recent")
    try:
        return resilience.call("orders", "GET", f"{ORDERS_URL}/orders/recent")
    except resilience.DependencyError as e:
        if settings.res().get("fallback"):
            return {"items": [], "degraded": True}
        raise HTTPException(502, f"注文サービスの呼び出しに失敗しました（{e.reason}）")
