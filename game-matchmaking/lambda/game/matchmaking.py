"""マッチング API（POST /match、GET /match/{ticketId}、DELETE /match/{ticketId}）

- POST   /match              マッチングを始める（FlexMatch にチケットを出す）
- GET    /match/{ticketId}   チケットの状況を見る（DynamoDB を読むだけ。GameLift には聞きに行かない）
- DELETE /match/{ticketId}   マッチングをやめる
"""

import json
import os
import time
import uuid

import boto3

from common import DEFAULT_RATING, PLAYERS_TABLE, TICKETS_TABLE, now_iso, player_id_from, response, to_plain

MATCHMAKING_CONFIG = os.environ.get("MATCHMAKING_CONFIG", "game-matchmaking-config")
TICKET_TTL_SECONDS = 6 * 3600  # チケットの記録は 6 時間で自動的に消える

gamelift = boto3.client("gamelift")
dynamodb = boto3.resource("dynamodb")
players = dynamodb.Table(PLAYERS_TABLE)
tickets = dynamodb.Table(TICKETS_TABLE)


def get_or_create_player(player_id):
    """プレイヤーの記録を読む。初めてなら、レーティング 1000 で作る"""
    item = players.get_item(Key={"playerId": player_id}).get("Item")
    if item:
        return item
    item = {"playerId": player_id, "rating": DEFAULT_RATING, "wins": 0, "losses": 0, "draws": 0, "createdAt": now_iso()}
    try:
        players.put_item(Item=item, ConditionExpression="attribute_not_exists(playerId)")
    except players.meta.client.exceptions.ConditionalCheckFailedException:
        item = players.get_item(Key={"playerId": player_id})["Item"]
    return item


def start_match(player_id):
    player = get_or_create_player(player_id)
    rating = int(player["rating"])
    ticket_id = str(uuid.uuid4())  # チケット ID に使える文字は英数字・ハイフン・ドットだけ

    # ① チケットの記録を先に作る（通知が先に届いても上書きされないよう、状態は if_not_exists で入れる）
    tickets.update_item(
        Key={"ticketId": ticket_id},
        UpdateExpression=(
            "SET playerId = :p, rating = :r, createdAt = :c, expiresAt = :e, "
            "#s = if_not_exists(#s, :queued), statusRank = if_not_exists(statusRank, :zero)"
        ),
        ExpressionAttributeNames={"#s": "status"},
        ExpressionAttributeValues={
            ":p": player_id,
            ":r": rating,
            ":c": now_iso(),
            ":e": int(time.time()) + TICKET_TTL_SECONDS,
            ":queued": "QUEUED",
            ":zero": 0,
        },
    )

    # ② FlexMatch にチケットを出す。ルールセットで使う属性（rating）をいっしょに渡す
    gamelift.start_matchmaking(
        TicketId=ticket_id,
        ConfigurationName=MATCHMAKING_CONFIG,
        Players=[{"PlayerId": player_id, "PlayerAttributes": {"rating": {"N": float(rating)}}}],
    )
    print(json.dumps({"event": "StartMatchmaking", "ticketId": ticket_id, "playerId": player_id, "rating": rating}))
    return response(202, {"ticketId": ticket_id, "status": "QUEUED", "rating": rating})


def get_ticket(player_id, ticket_id):
    item = tickets.get_item(Key={"ticketId": ticket_id}).get("Item")
    # 他人のチケットは見せない（接続情報が漏れると、なりすましで入られるおそれがある）
    if not item or item.get("playerId") != player_id:
        return response(404, {"message": "チケットが見つかりません"})
    body = {k: v for k, v in to_plain(item).items() if k not in ("expiresAt", "statusRank")}
    return response(200, body)


def cancel(player_id, ticket_id):
    item = tickets.get_item(Key={"ticketId": ticket_id}).get("Item")
    if not item or item.get("playerId") != player_id:
        return response(404, {"message": "チケットが見つかりません"})
    try:
        gamelift.stop_matchmaking(TicketId=ticket_id)
    except gamelift.exceptions.InvalidRequestException as err:
        # すでにマッチが決まった・時間切れになった、などで止められないことがある
        return response(409, {"message": f"止められませんでした: {err}"})
    return response(202, {"ticketId": ticket_id, "status": "CANCELLING"})


def handler(event, context):
    player_id = player_id_from(event)
    if not player_id:
        return response(401, {"message": "サインインが必要です"})

    method = event.get("requestContext", {}).get("http", {}).get("method", "")
    ticket_id = (event.get("pathParameters") or {}).get("ticketId")

    if method == "POST" and not ticket_id:
        return start_match(player_id)
    if method == "GET" and ticket_id:
        return get_ticket(player_id, ticket_id)
    if method == "DELETE" and ticket_id:
        return cancel(player_id, ticket_id)
    return response(400, {"message": "不明なリクエストです"})
