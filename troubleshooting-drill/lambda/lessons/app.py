"""あおぞら体操クラブ：体験教室の一覧と申し込み。申し込みは保存しない（練習用）"""
import base64
import json

LESSONS = [
    {"id": "kids", "title": "はじめてのマット運動", "day": "土曜 10:00"},
    {"id": "senior", "title": "いす体操", "day": "水曜 14:00"},
]


def reply(status: int, body: dict) -> dict:
    return {
        "statusCode": status,
        "headers": {"content-type": "application/json; charset=utf-8"},
        "body": json.dumps(body, ensure_ascii=False),
    }


def handler(event, context):
    route = event.get("routeKey")
    print(json.dumps({"level": "INFO", "message": "受信", "route": route}, ensure_ascii=False))
    if route == "GET /lessons":
        return reply(200, {"lessons": LESSONS})
    raw = event.get("body") or "{}"
    if event.get("isBase64Encoded"):
        raw = base64.b64decode(raw).decode("utf-8")
    try:
        lesson = json.loads(raw).get("lessonId")
    except (ValueError, AttributeError):
        lesson = None
    if lesson not in {x["id"] for x in LESSONS}:
        return reply(400, {"message": "教室を選んでください"})
    return reply(201, {"message": "申し込みを受け付けました", "lessonId": lesson})
