"""ランキング API

- GET /leaderboard?board=rating|daily|weekly&limit=10   上位のプレイヤー（だれでも見られる）
- GET /me                                               自分の成績・順位・最近の試合（サインインが必要）
"""

import os

import boto3
from boto3.dynamodb.conditions import Key

import ranking
from common import HISTORY_TABLE, PLAYERS_TABLE, player_id_from, response, to_plain
from valkey_lite import Valkey

dynamodb = boto3.resource("dynamodb")
players = dynamodb.Table(PLAYERS_TABLE)
history = dynamodb.Table(HISTORY_TABLE)

valkey = Valkey(os.environ.get("VALKEY_HOST", "localhost"), os.environ.get("VALKEY_PORT", "6379"))

BOARDS = ("rating", "daily", "weekly")


def top(board, limit):
    key = ranking.key_for(board)
    rows = valkey.zrevrange_withscores(key, 0, limit - 1)  # 大きい順に 0 番目〜(limit-1) 番目
    return {
        "board": board,
        "key": key,
        "ttlSeconds": valkey.ttl(key),  # -1 は期限なし、-2 はキーがない
        "totalPlayers": valkey.zcard(key),
        "entries": [{"rank": i + 1, "playerId": member, "score": int(score)} for i, (member, score) in enumerate(rows)],
    }


def me(player_id):
    item = players.get_item(Key={"playerId": player_id}).get("Item")
    if not item:
        return response(404, {"message": "まだ試合の記録がありません。python play.py match で対戦しましょう"})

    ranks = {}
    for board in BOARDS:
        key = ranking.key_for(board)
        rank = valkey.zrevrank(key, player_id)  # 0 はじまりの順位（いなければ None）
        score = valkey.zscore(key, player_id)
        ranks[board] = {"rank": None if rank is None else rank + 1, "score": None if score is None else int(score)}

    recent = history.query(
        KeyConditionExpression=Key("playerId").eq(player_id),
        ScanIndexForward=False,  # 新しい順
        Limit=10,
    )["Items"]
    return response(200, {"player": item, "ranks": ranks, "recent": to_plain(recent)})


def handler(event, context):
    route = event.get("routeKey", "")
    if route == "GET /me":
        player_id = player_id_from(event)
        if not player_id:
            return response(401, {"message": "サインインが必要です"})
        return me(player_id)

    params = event.get("queryStringParameters") or {}
    board = params.get("board", "rating")
    if board not in BOARDS:
        return response(400, {"message": f"board は {', '.join(BOARDS)} のどれかにしてください"})
    try:
        limit = max(1, min(int(params.get("limit", "10")), 100))
    except ValueError:
        return response(400, {"message": "limit は数字で指定してください"})
    return response(200, top(board, limit))
