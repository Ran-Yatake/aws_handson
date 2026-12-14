"""レスポンスの作り方・ID・入力チェックなど、小さな共通部品。"""
import base64
import json
import re
import secrets
import time
from datetime import datetime, timezone
from decimal import Decimal


class ApiError(Exception):
    """この例外を投げると、そのステータスコードで JSON のエラーを返す。"""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def _default(value):
    # DynamoDB の数値は Decimal で返ってくるので、JSON にできる形にする
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    raise TypeError(f"not serializable: {type(value)}")


def response(status: int, body) -> dict:
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store"},
        "body": json.dumps(body, ensure_ascii=False, default=_default),
    }


def parse_body(event) -> dict:
    raw = event.get("body") or ""
    if event.get("isBase64Encoded"):
        raw = base64.b64decode(raw).decode("utf-8")
    if not raw:
        return {}
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        raise ApiError(400, "body must be JSON")
    if not isinstance(data, dict):
        raise ApiError(400, "body must be a JSON object")
    return data


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def new_id() -> str:
    """時刻順に並ぶ ID（ミリ秒の時刻 + ランダム）。SK に使うと、作った順に並ぶ。"""
    return f"{int(time.time() * 1000):013d}-{secrets.token_hex(3)}"


def require_text(data: dict, key: str, max_len: int, required: bool = True) -> str:
    value = data.get(key)
    if value is None or (isinstance(value, str) and not value.strip()):
        if required:
            raise ApiError(400, f"{key} is required")
        return ""
    if not isinstance(value, str):
        raise ApiError(400, f"{key} must be a string")
    value = value.strip()
    if len(value) > max_len:
        raise ApiError(400, f"{key} must be {max_len} characters or less")
    return value


DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
ID_RE = re.compile(r"^[0-9a-f-]{1,64}$")


def check_id(value: str, name: str) -> str:
    """パスに入ってくる ID の形をチェックする（キーに変な文字が混ざらないように）。"""
    if not value or not ID_RE.match(value):
        raise ApiError(400, f"invalid {name}")
    return value
