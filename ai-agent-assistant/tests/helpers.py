import base64
import json
import sys
from datetime import datetime
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent.parent
for folder in ("agent", "lambda/approvals", "tools", "eval"):
    sys.path.insert(0, str(ROOT / folder))

from facility import seed  # noqa: E402
from facility.approvals import JST  # noqa: E402
from facility.identity import User  # noqa: E402
from facility.store import MemoryStore  # noqa: E402

NOW = datetime(2027, 1, 12, 9, 0, tzinfo=JST)
SUBS = {n: f"sub-{n}" for n in seed.USERS}
STAFF_A, STAFF_B, SOUMU = (User(SUBS[n], n, g) for n, g in seed.USERS.items())
SOUMU_2 = User("sub-soumu-b", "soumu-b", ("soumu",))


def memory_store(inject: bool = False) -> MemoryStore:
    return MemoryStore(NOW.date(), SUBS, inject)


def fake_token(**claims) -> str:
    """署名のない、テスト専用のトークン"""
    body = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")
    return f"Bearer header.{body}.signature"


class ScriptedModel:
    """決めた返事を、順番に返すモデル"""

    def __init__(self, *replies):
        self.replies, self.requests = list(replies), []

    def converse(self, **kwargs):
        self.requests.append(json.loads(json.dumps(kwargs)))
        content, reason = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        return {"output": {"message": {"role": "assistant", "content": content}}, "stopReason": reason,
                "usage": {"inputTokens": 100, "outputTokens": 10}}


def use(name, tool_id="t1", **args):
    return {"toolUse": {"toolUseId": tool_id, "name": name, "input": args}}
