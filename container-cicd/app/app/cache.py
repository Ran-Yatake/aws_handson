"""キャッシュ（ElastiCache Serverless for Valkey）。

- 呼び出し番号のカウンター（INCR）: 2 つ以上のタスクが動いていても、番号が重ならない。
- 呼び出しボードのキャッシュ: よく見られるページの中身を数秒だけ覚えておき、DB への問い合わせを減らす。
- キャッシュが使えなくても、アプリは止めない（DB だけで動き続ける）。
- CACHE_HOST が空のときは、キャッシュを使わない（テスト・ローカル用）。
"""
import json
import logging
import os
import threading
import time

logger = logging.getLogger("mogiten.cache")

TICKET_KEY = "mogiten:ticket_counter"
BOARD_KEY = "mogiten:board"
BOARD_TTL_SECONDS = int(os.environ.get("BOARD_CACHE_SECONDS", "5"))


class Cache:
    def __init__(self) -> None:
        self._host = os.environ.get("CACHE_HOST", "")
        self._port = int(os.environ.get("CACHE_PORT", "6379"))
        self._client = None
        self._lock = threading.Lock()
        self._retry_after = 0.0

    @property
    def enabled(self) -> bool:
        return bool(self._host)

    def _get_client(self):
        if not self.enabled or time.time() < self._retry_after:
            return None
        if self._client is not None:
            return self._client
        with self._lock:
            if self._client is None:
                try:
                    import valkey  # CACHE_HOST が空のときは読み込まない

                    # サーバーレスのキャッシュは TLS 必須・クラスターモードのクライアントで接続する
                    self._client = valkey.ValkeyCluster(
                        host=self._host,
                        port=self._port,
                        ssl=True,
                        socket_timeout=1.0,
                        socket_connect_timeout=2.0,
                    )
                except Exception as e:  # noqa: BLE001
                    logger.warning("キャッシュに接続できません（DB だけで続けます）: %s", e)
                    self._retry_after = time.time() + 30
                    return None
        return self._client

    def _failed(self, e: Exception) -> None:
        logger.warning("キャッシュの操作に失敗しました（DB だけで続けます）: %s", e)
        self._client = None
        self._retry_after = time.time() + 30

    def next_ticket(self) -> int | None:
        client = self._get_client()
        if client is None:
            return None
        try:
            return int(client.incr(TICKET_KEY))
        except Exception as e:  # noqa: BLE001
            self._failed(e)
            return None

    def ensure_ticket_at_least(self, value: int) -> None:
        # キャッシュが空になった（作り直した）ときに、DB の番号より小さくならないようにする
        client = self._get_client()
        if client is None:
            return
        try:
            current = client.get(TICKET_KEY)
            if current is None or int(current) < value:
                client.set(TICKET_KEY, value)
        except Exception as e:  # noqa: BLE001
            self._failed(e)

    def get_board(self) -> list[dict] | None:
        client = self._get_client()
        if client is None:
            return None
        try:
            raw = client.get(BOARD_KEY)
            return json.loads(raw) if raw else None
        except Exception as e:  # noqa: BLE001
            self._failed(e)
            return None

    def put_board(self, orders: list[dict]) -> None:
        client = self._get_client()
        if client is None:
            return
        try:
            client.set(BOARD_KEY, json.dumps(orders, ensure_ascii=False), ex=BOARD_TTL_SECONDS)
        except Exception as e:  # noqa: BLE001
            self._failed(e)

    def clear_board(self) -> None:
        client = self._get_client()
        if client is None:
            return
        try:
            client.delete(BOARD_KEY)
        except Exception as e:  # noqa: BLE001
            self._failed(e)
