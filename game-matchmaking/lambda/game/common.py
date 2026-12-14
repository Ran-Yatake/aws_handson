"""Lambda で共通に使う小さな関数"""

import json
import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal

JST = timezone(timedelta(hours=9))

PLAYERS_TABLE = os.environ.get("PLAYERS_TABLE", "game-matchmaking-players")
MATCHES_TABLE = os.environ.get("MATCHES_TABLE", "game-matchmaking-matches")
HISTORY_TABLE = os.environ.get("HISTORY_TABLE", "game-matchmaking-history")
TICKETS_TABLE = os.environ.get("TICKETS_TABLE", "game-matchmaking-tickets")

DEFAULT_RATING = 1000


def now_iso():
    """いまの日時（UTC、ISO 8601 形式）"""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def to_plain(value):
    """DynamoDB の Decimal を、JSON にできる int / float に直す"""
    if isinstance(value, list):
        return [to_plain(v) for v in value]
    if isinstance(value, dict):
        return {k: to_plain(v) for k, v in value.items()}
    if isinstance(value, Decimal):
        return int(value) if value == int(value) else float(value)
    return value


def response(status, body):
    """API Gateway（HTTP API）に返す形"""
    return {
        "statusCode": status,
        "headers": {"content-type": "application/json; charset=utf-8", "access-control-allow-origin": "*"},
        "body": json.dumps(to_plain(body), ensure_ascii=False),
    }


def player_id_from(event):
    """JWT（Cognito の ID トークン）の中身から、プレイヤー名を取り出す。

    API Gateway が署名と有効期限を確認済みなので、ここでは読むだけでよい。
    """
    claims = event.get("requestContext", {}).get("authorizer", {}).get("jwt", {}).get("claims", {})
    return claims.get("cognito:username")
