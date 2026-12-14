"""FlexMatch の通知（SNS 経由）を受け取り、チケットの状況を DynamoDB に書く。

クライアントは GET /match/{ticketId} でこの記録を読みます。
GameLift の DescribeMatchmaking を何度も呼ぶ（ポーリングする）と、API の呼び出し回数の上限に
すぐ届いてしまうため、公式ドキュメントでも通知を使うことが勧められています。
"""

import json

import boto3

from common import TICKETS_TABLE, now_iso

dynamodb = boto3.resource("dynamodb")
tickets = dynamodb.Table(TICKETS_TABLE)

# 通知の種類 → チケットの状態と「進み具合」。SNS の通知は順番どおりに届くとは限らないので、
# 進み具合（rank）が戻る更新は無視する（例: 「成立」のあとに遅れて届いた「探し中」）
STATUS = {
    "MatchmakingSearching": ("SEARCHING", 1),
    "PotentialMatchCreated": ("PLACING", 2),  # 相手が決まり、ゲームサーバーを探している
    "MatchmakingSucceeded": ("COMPLETED", 3),  # ゲームセッションができた。接続先が分かる
    "MatchmakingTimedOut": ("TIMED_OUT", 3),
    "MatchmakingCancelled": ("CANCELLED", 3),
    "MatchmakingFailed": ("FAILED", 3),
}


def update_ticket(ticket_id, status, rank, extra):
    names = {"#s": "status"}
    values = {":s": status, ":r": rank, ":u": now_iso()}
    sets = ["#s = :s", "statusRank = :r", "updatedAt = :u"]
    for i, (key, value) in enumerate(extra.items()):
        names[f"#k{i}"] = key
        values[f":v{i}"] = value
        sets.append(f"#k{i} = :v{i}")
    try:
        tickets.update_item(
            Key={"ticketId": ticket_id},
            UpdateExpression="SET " + ", ".join(sets),
            ConditionExpression="attribute_not_exists(statusRank) OR statusRank < :r",
            ExpressionAttributeNames=names,
            ExpressionAttributeValues=values,
        )
    except tickets.meta.client.exceptions.ConditionalCheckFailedException:
        print(json.dumps({"event": "skip-old-notification", "ticketId": ticket_id, "status": status}))


def handle_event(event):
    detail = event.get("detail", {})
    kind = detail.get("type")
    if kind not in STATUS:
        return
    status, rank = STATUS[kind]
    session = detail.get("gameSessionInfo") or {}
    session_players = session.get("players", [])

    for ticket in detail.get("tickets", []):
        extra = {"lastEvent": kind}
        if kind == "MatchmakingSucceeded":
            me = ticket["players"][0]["playerId"]  # 1 チケット = 1 人
            mine = next((p for p in session_players if p.get("playerId") == me), {})
            extra.update(
                {
                    "matchId": detail.get("matchId", ""),
                    "gameSessionArn": session.get("gameSessionArn", ""),
                    "ipAddress": session.get("ipAddress", ""),
                    "port": session.get("port", 0),
                    "playerSessionId": mine.get("playerSessionId", ""),
                    "team": mine.get("team", ""),
                    "opponents": [p["playerId"] for p in session_players if p.get("playerId") != me],
                }
            )
        if kind in ("MatchmakingTimedOut", "MatchmakingFailed"):
            extra["reason"] = detail.get("reason", "") or detail.get("message", "")
        update_ticket(ticket["ticketId"], status, rank, extra)

    # CloudWatch Logs で流れを追えるように、1 行の JSON で出す（05 章で使う）
    print(
        json.dumps(
            {
                "event": kind,
                "tickets": [t["ticketId"] for t in detail.get("tickets", [])],
                "players": [p["playerId"] for t in detail.get("tickets", []) for p in t.get("players", [])],
                "matchId": detail.get("matchId"),
            },
            ensure_ascii=False,
        )
    )


def handler(event, context):
    for record in event.get("Records", []):
        message = json.loads(record["Sns"]["Message"])
        handle_event(message)
