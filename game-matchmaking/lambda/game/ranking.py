"""リーダーボードのキーの名前と保存期間（TTL）を決める"""

from datetime import datetime

from common import JST

PREFIX = "starpick:lb"

# 日次・週次のランキングは、期間が終わってもしばらく見られるように少し長めに残す
DAILY_TTL_SECONDS = 3 * 24 * 3600  # 3 日
WEEKLY_TTL_SECONDS = 15 * 24 * 3600  # 15 日

# 日次・週次のランキングの点数（勝ち 3・引き分け 1・負け 0）
POINTS = {"win": 3, "draw": 1, "loss": 0}


def rating_key():
    """通算のレーティングのランキング（期限なし）"""
    return f"{PREFIX}:rating"


def daily_key(at=None):
    """日次ランキング。日付は日本時間で区切る（例: starpick:lb:daily:2026-12-09）"""
    at = at or datetime.now(JST)
    return f"{PREFIX}:daily:{at.astimezone(JST):%Y-%m-%d}"


def weekly_key(at=None):
    """週次ランキング。ISO 週番号で区切る（例: starpick:lb:weekly:2026-W50。週は月曜はじまり）"""
    at = (at or datetime.now(JST)).astimezone(JST)
    year, week, _ = at.isocalendar()
    return f"{PREFIX}:weekly:{year}-W{week:02d}"


def key_for(board, at=None):
    """board（rating / daily / weekly）からキーの名前を返す"""
    if board == "rating":
        return rating_key()
    if board == "daily":
        return daily_key(at)
    if board == "weekly":
        return weekly_key(at)
    raise ValueError(f"unknown board: {board}")

