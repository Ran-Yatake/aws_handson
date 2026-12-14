"""テストでは DB とキャッシュを使わない（メモリに保存する）。"""
import os

import pytest

os.environ.setdefault("STORE", "memory")
os.environ.setdefault("CACHE_HOST", "")

from fastapi.testclient import TestClient  # noqa: E402

from app import release  # noqa: E402
from app.cache import Cache  # noqa: E402
from app.main import create_app  # noqa: E402
from app.store import MemoryStore  # noqa: E402


@pytest.fixture(autouse=True)
def no_random_errors(monkeypatch):
    # ERROR_RATE は「本番でだけ、ときどき起きるエラー」を真似るスイッチ（06 章）。
    # テストが偶然で落ちたり通ったりしないように、テストの中では 0 にする
    monkeypatch.setattr(release, "ERROR_RATE", 0.0)


@pytest.fixture()
def client():
    app = create_app(store=MemoryStore(), cache=Cache())
    with TestClient(app) as c:
        yield c
