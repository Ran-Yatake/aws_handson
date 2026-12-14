"""アプリの入り口。環境変数 SERVICE_ROLE で、どのサービスとして動くかが決まる。

    storefront: お店の入り口（ALB の後ろ）  → orders・inventory を呼ぶ
    orders:     注文サービス               → inventory を呼ぶ・DynamoDB に保存
    inventory:  在庫サービス               → DynamoDB
"""
import contextlib
import time
import traceback

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from . import resilience
from .common import APP_VERSION, SERVICE, InjectedFault, current_trace_id, log, settings, task_info


@contextlib.asynccontextmanager
async def lifespan(_app: FastAPI):
    """起動したときに 1 回だけ動く"""
    settings.start()  # Parameter Store の設定を、10 秒ごとに読み直し始める
    if SERVICE == "inventory":
        from .inventory import seed

        seed()  # 在庫がなければ、商品を登録する
    log("INFO", "起動しました", version=APP_VERSION)
    yield


app = FastAPI(title=f"hoshizora-{SERVICE}", docs_url=None, redoc_url=None, lifespan=lifespan)

if SERVICE == "storefront":
    from .storefront import router
elif SERVICE == "orders":
    from .orders import router
elif SERVICE == "inventory":
    from .inventory import router
else:
    raise SystemExit(f"SERVICE_ROLE が正しくありません: {SERVICE}")
app.include_router(router)


@app.middleware("http")
async def access_log(request: Request, call_next):
    """すべてのリクエストを 1 行の JSON で記録する（/health は数が多いので記録しない）"""
    started = time.time()
    try:
        response = await call_next(request)
        status = response.status_code
        error = None
    except Exception as e:  # noqa: BLE001  ハンドラーで受け止められなかった例外（= バグ）
        status = 500
        error = e
        response = JSONResponse({"detail": "サーバー内部のエラーです", "traceId": current_trace_id()}, status_code=500)
    if request.url.path != "/health":
        fields = {
            "method": request.method,
            "path": request.url.path,
            "status": status,
            "durationMs": int((time.time() - started) * 1000),
        }
        if error is not None:
            kind = "injected" if isinstance(error, InjectedFault) else "bug"
            fields.update(errorType=type(error).__name__, error=str(error), errorKind=kind,
                          stack=traceback.format_exception(error)[-3:])
        level = "ERROR" if status >= 500 else ("WARN" if status >= 400 else "INFO")
        log(level, "request", **fields)
    return response


@app.get("/health")
def health():
    # 自分自身が動いているかだけを答える（呼び出し先の様子は見ない。理由は 07 章）
    return {"status": "ok"}


@app.get("/api/info")
def info():
    return {
        "service": SERVICE,
        "version": APP_VERSION,
        **task_info(),
        "resilience": settings.res().get("mode", "before"),
        "breakers": resilience.breaker_states(),
    }
