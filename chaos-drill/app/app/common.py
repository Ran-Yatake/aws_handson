"""3 つのサービスで共通に使う部品。

- 設定（Parameter Store の「わざと壊す」スイッチと「改善モード」）を 10 秒ごとに読み直す
- 1 行 1 JSON のログ（トレース ID 付き。Logs Insights で検索しやすい）
- タスクの情報（タスク ID・AZ）
- わざと遅くする・わざとエラーにする（fault_point）
"""
import json
import logging
import os
import random
import sys
import threading
import time
import urllib.request

SERVICE = os.environ.get("SERVICE_ROLE", "storefront")
APP_VERSION = os.environ.get("APP_VERSION", "local")
FAULTS_PARAM = os.environ.get("FAULTS_PARAM", "")
RESILIENCE_PARAM = os.environ.get("RESILIENCE_PARAM", "")
REFRESH_SECONDS = 10

# 設定が読めないときに使う値（= 壊れていない・改善前）
DEFAULT_FAULTS: dict = {
    "storefront": {"latency_ms": 0, "error_rate": 0.0},
    "orders": {"latency_ms": 0, "error_rate": 0.0, "bug": False},
    "inventory": {"latency_ms": 0, "error_rate": 0.0, "db_pool_size": 10, "db_hold_ms": 0},
}
DEFAULT_RESILIENCE: dict = {
    "mode": "before",
    "timeout_s": 30.0,
    "retries": 0,
    "backoff_ms": 100,
    "circuit_breaker": False,
    "cb_failure_threshold": 5,
    "cb_reset_s": 15,
    "fallback": False,
}

# ------------------------------------------------------------
# ログ: 1 行 1 JSON。トレース ID を入れておくと、ログ → トレースとたどれる
# ------------------------------------------------------------
try:  # ADOT（opentelemetry-instrument）で起動したときだけ使える
    from opentelemetry import trace as _otel_trace
except ImportError:  # ローカルで計測なしに動かすとき
    _otel_trace = None


def current_trace_id() -> str:
    """X-Ray の形式（1-xxxxxxxx-yyyy...）のトレース ID。計測していなければ空文字。"""
    if _otel_trace is None:
        return ""
    ctx = _otel_trace.get_current_span().get_span_context()
    if not ctx.is_valid:
        return ""
    h = format(ctx.trace_id, "032x")
    return f"1-{h[:8]}-{h[8:]}"


_logger = logging.getLogger("chaos-drill")
_handler = logging.StreamHandler(sys.stdout)
_handler.setFormatter(logging.Formatter("%(message)s"))
_logger.addHandler(_handler)
_logger.setLevel(logging.INFO)
_logger.propagate = False


def log(level: str, msg: str, **fields) -> None:
    record = {
        "level": level,
        "service": SERVICE,
        "msg": msg,
        "traceId": current_trace_id(),
        "task": task_info()["taskId"],
        "az": task_info()["az"],
        **fields,
    }
    _logger.info(json.dumps(record, ensure_ascii=False, default=str))


# ------------------------------------------------------------
# タスクの情報（ECS のタスクメタデータエンドポイントから 1 回だけ読む）
# ------------------------------------------------------------
_task_cache: dict = {}


def task_info() -> dict:
    if _task_cache:
        return _task_cache
    info = {"taskId": "local", "az": "local"}
    uri = os.environ.get("ECS_CONTAINER_METADATA_URI_V4")
    if uri:
        try:
            with urllib.request.urlopen(f"{uri}/task", timeout=2) as res:
                meta = json.loads(res.read())
            info = {"taskId": meta["TaskARN"].rsplit("/", 1)[-1][:8], "az": meta.get("AvailabilityZone", "?")}
        except Exception:  # noqa: BLE001
            info = {"taskId": "unknown", "az": "unknown"}
    _task_cache.update(info)
    return _task_cache


# ------------------------------------------------------------
# 設定: Parameter Store を 10 秒ごとに読み直す（コードを変えずに、壊す・直すを切り替える）
# ------------------------------------------------------------
class Settings:
    def __init__(self) -> None:
        self.faults = json.loads(json.dumps(DEFAULT_FAULTS))
        self.resilience = dict(DEFAULT_RESILIENCE)
        self._lock = threading.Lock()
        self._started = False

    def start(self) -> None:
        if self._started or not (FAULTS_PARAM and RESILIENCE_PARAM):
            return
        self._started = True
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self) -> None:
        import boto3  # 起動を速くするため、ここで読み込む

        ssm = boto3.client("ssm")
        last_text = ""
        while True:
            try:
                # 設定を読む呼び出しそのものは、トレースに出さない（毎 10 秒の「雑音」になるため）
                with _suppress():
                    res = ssm.get_parameters(Names=[FAULTS_PARAM, RESILIENCE_PARAM])
                values = {p["Name"]: p["Value"] for p in res.get("Parameters", [])}
                faults = json.loads(values.get(FAULTS_PARAM, "{}"))
                resilience = json.loads(values.get(RESILIENCE_PARAM, "{}"))
                with self._lock:
                    for svc, default in DEFAULT_FAULTS.items():
                        self.faults[svc] = {**default, **faults.get(svc, {})}
                    self.resilience = {**DEFAULT_RESILIENCE, **resilience}
                text = json.dumps([self.faults.get(SERVICE), self.resilience], sort_keys=True)
                if text != last_text:
                    log("INFO", "設定を読み込みました", faults=self.faults.get(SERVICE), resilience=self.resilience)
                    last_text = text
            except Exception as e:  # noqa: BLE001
                log("WARN", "設定を読めませんでした（前の値を使い続けます）", error=str(e))
            time.sleep(REFRESH_SECONDS)

    def fault(self, service: str = SERVICE) -> dict:
        with self._lock:
            return dict(self.faults.get(service, {}))

    def res(self) -> dict:
        with self._lock:
            return dict(self.resilience)


def _suppress():
    try:
        from opentelemetry.instrumentation.utils import suppress_instrumentation

        return suppress_instrumentation()
    except Exception:  # noqa: BLE001
        import contextlib

        return contextlib.nullcontext()


settings = Settings()


class InjectedFault(Exception):
    """わざと起こしたエラー（ログで見分けられるように、専用の例外にする）"""


def fault_point(where: str) -> None:
    """リクエストの処理の最初に呼ぶ。設定に応じて、わざと遅くする・わざとエラーにする。"""
    f = settings.fault()
    latency = int(f.get("latency_ms", 0) or 0)
    if latency > 0:
        time.sleep(latency / 1000)
    rate = float(f.get("error_rate", 0) or 0)
    if rate > 0 and random.random() < rate:
        raise InjectedFault(f"{where}: わざと起こしたエラー（error_rate={rate}）")
