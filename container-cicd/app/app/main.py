"""ひだまり祭 模擬店オーダー（FastAPI）。

画面:
    GET  /          メニューと注文
    POST /orders    注文する → 呼び出し番号を表示
    GET  /board     呼び出しボード（キャッシュを使う）
    GET  /kitchen   厨房の画面（できあがり・受け渡し）
API:
    GET  /health       ALB のヘルスチェック用（DB やキャッシュは見ない）
    GET  /api/version  どのバージョン・どのタスクが返事をしたか
    GET  /api/board    呼び出しボードの中身（tools/traffic.py が使う）
"""
import json
import logging
import random
import sys
import time
from pathlib import Path

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import release
from .cache import Cache
from .menu import MAX_QUANTITY, MENU, find_item, total_price
from .runtime_info import APP_VERSION, TASK_INFO
from .store import create_store

BASE_DIR = Path(__file__).resolve().parent

# ログは 1 行 1 つの JSON にして標準出力へ（awslogs が CloudWatch Logs に送る）
logging.basicConfig(level=logging.INFO, stream=sys.stdout, format="%(message)s")
logger = logging.getLogger("mogiten")

# わざとエラーにする対象のパス（06 章）。/health と /api/version は対象外
ERROR_TARGET_PATHS = ("/", "/orders", "/board", "/kitchen", "/api/board")


def log_json(**fields) -> None:
    fields.setdefault("version", APP_VERSION)
    fields.setdefault("task", TASK_INFO["taskId"])
    logger.info(json.dumps(fields, ensure_ascii=False))


def create_app(store=None, cache=None) -> FastAPI:
    app = FastAPI(title="ひだまり祭 模擬店オーダー", docs_url=None, redoc_url=None)
    app.state.store = store or create_store()
    app.state.cache = cache or Cache()
    templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
    app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")

    def page_context(request: Request, **extra) -> dict:
        return {
            "request": request,
            "release_name": release.RELEASE_NAME,
            "badge_color": release.BADGE_COLOR,
            "version": APP_VERSION,
            "task": TASK_INFO,
            "menu": MENU,
            "max_quantity": MAX_QUANTITY,
            **extra,
        }

    @app.middleware("http")
    async def access_log_and_fault_injection(request: Request, call_next):
        started = time.perf_counter()
        path = request.url.path
        if release.ERROR_RATE > 0 and path in ERROR_TARGET_PATHS and random.random() < release.ERROR_RATE:
            # 06 章: 「/health は正常だが、一部のリクエストが失敗する版」をわざと作る
            response = JSONResponse({"error": "わざと起こしたエラーです（06 章）"}, status_code=500)
        else:
            try:
                response = await call_next(request)
            except Exception as e:  # noqa: BLE001
                log_json(level="ERROR", msg="unhandled", path=path, error=repr(e))
                response = JSONResponse({"error": "サーバーでエラーが起きました"}, status_code=500)
        if path != "/health":  # ヘルスチェックは数が多いのでログに出さない
            log_json(
                level="ERROR" if response.status_code >= 500 else "INFO",
                method=request.method,
                path=path,
                status=response.status_code,
                ms=round((time.perf_counter() - started) * 1000, 1),
            )
        return response

    # ------------------------------------------------------------
    # ヘルスチェック・バージョン
    # ------------------------------------------------------------
    @app.get("/health")
    def health():
        if release.BREAK_HEALTH:
            # 06 章: ヘルスチェックに落ちる版
            return JSONResponse({"status": "broken", "version": APP_VERSION}, status_code=503)
        # DB やキャッシュは確かめない（DB が一時停止していても、コンテナ自体は元気なら OK）
        return {"status": "ok", "version": APP_VERSION}

    @app.get("/api/version")
    def version():
        return {
            "version": APP_VERSION,
            "release": release.RELEASE_NAME,
            "color": release.BADGE_COLOR,
            "taskId": TASK_INFO["taskId"],
            "az": TASK_INFO["az"],
        }

    # ------------------------------------------------------------
    # 注文
    # ------------------------------------------------------------
    @app.get("/", response_class=HTMLResponse)
    def index(request: Request):
        return templates.TemplateResponse(request, "index.html", page_context(request))

    @app.post("/orders", response_class=HTMLResponse)
    def create_order(request: Request, item_id: str = Form(...), quantity: int = Form(1)):
        item = find_item(item_id)
        if item is None:
            raise HTTPException(status_code=400, detail="メニューにない商品です")
        try:
            total = total_price(item, quantity)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e)) from e

        store = app.state.store
        cache = app.state.cache
        # 呼び出し番号: キャッシュの INCR で決める（どのタスクが受けても番号が重ならない）
        ticket = cache.next_ticket()
        source = "cache"
        if ticket is None:
            ticket = store.next_ticket_from_db()  # キャッシュが使えないときの予備
            source = "db"
            cache.ensure_ticket_at_least(ticket)
        order = store.add_order(ticket, item.item_id, quantity, total, APP_VERSION)
        cache.clear_board()  # ボードの中身が変わったので、キャッシュを消す
        log_json(level="INFO", msg="order", ticket=ticket, item=item.item_id, qty=quantity, ticket_source=source)
        return templates.TemplateResponse(
            request, "ordered.html", page_context(request, order=order, item=item, ticket_source=source)
        )

    # ------------------------------------------------------------
    # 呼び出しボード（キャッシュを使う）
    # ------------------------------------------------------------
    def load_board() -> tuple[list[dict], str]:
        cache = app.state.cache
        cached = cache.get_board()
        if cached is not None:
            return cached, "HIT"
        orders = app.state.store.list_active()
        cache.put_board(orders)
        return orders, "MISS" if cache.enabled else "OFF"

    @app.get("/board", response_class=HTMLResponse)
    def board(request: Request):
        orders, cache_status = load_board()
        cooking = [o for o in orders if o["status"] == "COOKING"]
        ready = [o for o in orders if o["status"] == "READY"]
        return templates.TemplateResponse(
            request, "board.html", page_context(request, cooking=cooking, ready=ready, cache_status=cache_status)
        )

    @app.get("/api/board")
    def api_board():
        orders, cache_status = load_board()
        return {
            "version": APP_VERSION,
            "taskId": TASK_INFO["taskId"],
            "cache": cache_status,
            "cooking": [o["ticket_no"] for o in orders if o["status"] == "COOKING"],
            "ready": [o["ticket_no"] for o in orders if o["status"] == "READY"],
        }

    # ------------------------------------------------------------
    # 厨房（学習用: 認証なし）
    # ------------------------------------------------------------
    @app.get("/kitchen", response_class=HTMLResponse)
    def kitchen(request: Request):
        orders = app.state.store.list_active()  # 厨房は最新を見たいのでキャッシュを使わない
        names = {m.item_id: m.name for m in MENU}
        return templates.TemplateResponse(request, "kitchen.html", page_context(request, orders=orders, names=names))

    @app.post("/kitchen/{order_id}/{action}")
    def kitchen_action(order_id: int, action: str):
        status = {"ready": "READY", "pickup": "PICKED_UP"}.get(action)
        if status is None:
            raise HTTPException(status_code=404, detail="ない操作です")
        if not app.state.store.set_status(order_id, status):
            raise HTTPException(status_code=404, detail="注文が見つかりません")
        app.state.cache.clear_board()
        return RedirectResponse("/kitchen", status_code=303)

    return app


app = create_app()
