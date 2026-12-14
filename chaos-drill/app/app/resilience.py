"""ほかのサービスを呼び出す部品（07 章で読む）。

「改善モード」（Parameter Store の /chaos-drill/resilience）によって、ふるまいが変わります。

| 設定              | 改善前（before）  | 改善後（after）              |
|-------------------|-------------------|------------------------------|
| timeout_s         | 30 秒（ほぼ待つ） | 1 秒（早めにあきらめる）     |
| retries           | 0 回              | 2 回（待ち時間を少しずつ伸ばし、ゆらぎを入れる） |
| circuit_breaker   | なし              | あり（失敗が続いたら、しばらく呼ばない）       |
| fallback          | なし              | あり（呼び出し元で「代わりの答え」を返す）     |
"""
import random
import threading
import time

import httpx

from .common import log, settings


class DependencyError(Exception):
    """呼び出し先が失敗した（タイムアウト・つながらない・5xx・回路が開いている）"""

    def __init__(self, target: str, reason: str, status: int = 0):
        super().__init__(f"{target}: {reason}")
        self.target = target
        self.reason = reason
        self.status = status


class CircuitBreaker:
    """サーキットブレーカー（回路遮断器）。

    CLOSED（ふつう）→ 失敗が続くと OPEN（呼ばずにすぐ失敗）→ 一定時間後に HALF_OPEN（1 回だけ試す）
    """

    def __init__(self, name: str) -> None:
        self.name = name
        self.state = "CLOSED"
        self.failures = 0
        self.opened_at = 0.0
        self._lock = threading.Lock()

    def allow(self, reset_s: float) -> bool:
        with self._lock:
            if self.state == "OPEN":
                if time.time() - self.opened_at >= reset_s:
                    self.state = "HALF_OPEN"  # 1 回だけ通して、直ったか確かめる
                    log("INFO", "回路を半開きにして、試しに 1 回呼びます", target=self.name, breaker="HALF_OPEN")
                    return True
                return False
            return True

    def success(self) -> None:
        with self._lock:
            if self.state != "CLOSED":
                log("INFO", "回路を閉じました（呼び出し先が回復）", target=self.name, breaker="CLOSED")
            self.state = "CLOSED"
            self.failures = 0

    def failure(self, threshold: int) -> None:
        with self._lock:
            self.failures += 1
            if self.state == "HALF_OPEN" or (self.state == "CLOSED" and self.failures >= threshold):
                self.state = "OPEN"
                self.opened_at = time.time()
                log("WARN", "回路を開きました（しばらく呼び出しを止めます）", target=self.name, breaker="OPEN",
                    failures=self.failures)


_breakers: dict[str, CircuitBreaker] = {}


def breaker_states() -> dict:
    return {name: b.state for name, b in _breakers.items()}


def call(target: str, method: str, url: str, json_body: dict | None = None) -> dict:
    """ほかのサービスを呼び出して、JSON を返す。失敗したら DependencyError。"""
    cfg = settings.res()
    breaker = _breakers.setdefault(target, CircuitBreaker(target))
    use_breaker = bool(cfg.get("circuit_breaker"))
    if use_breaker and not breaker.allow(float(cfg.get("cb_reset_s", 15))):
        raise DependencyError(target, "回路が開いているので呼び出しませんでした（circuit open）", 503)

    attempts = 1 + int(cfg.get("retries", 0))
    timeout = float(cfg.get("timeout_s", 30))
    last: DependencyError | None = None
    for attempt in range(1, attempts + 1):
        started = time.time()
        try:
            # 呼び出しごとに接続を作る（DNS をそのつど引き、別のタスクに当たるようにする）
            with httpx.Client(timeout=timeout) as client:
                res = client.request(method, url, json=json_body)
            if res.status_code >= 500:
                raise DependencyError(target, f"HTTP {res.status_code}: {res.text[:200]}", res.status_code)
            if use_breaker:
                breaker.success()
            if res.status_code >= 400:
                # 4xx は「頼み方が悪い」ので、リトライしない
                raise DependencyError(target, f"HTTP {res.status_code}: {res.text[:200]}", res.status_code)
            return res.json()
        except DependencyError as e:
            last = e
            if 400 <= e.status < 500:
                raise
        except httpx.TimeoutException:
            last = DependencyError(target, f"タイムアウト（{timeout} 秒）", 504)
        except httpx.HTTPError as e:
            last = DependencyError(target, f"つながりません（{type(e).__name__}）", 502)
        elapsed = int((time.time() - started) * 1000)
        log("WARN", "呼び出しに失敗しました", target=target, attempt=attempt, attempts=attempts,
            reason=last.reason, elapsedMs=elapsed)
        if use_breaker:
            breaker.failure(int(cfg.get("cb_failure_threshold", 5)))
            if breaker.state == "OPEN":
                break
        if attempt < attempts:
            # 指数バックオフ + ジッター（全員が同時にリトライして、相手をさらに苦しめないように）
            base = float(cfg.get("backoff_ms", 100)) / 1000
            time.sleep(base * (2 ** (attempt - 1)) * random.uniform(0.5, 1.5))
    assert last is not None
    raise last
