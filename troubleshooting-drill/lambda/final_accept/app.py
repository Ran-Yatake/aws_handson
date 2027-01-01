"""つばめ文具店：注文を受け付けて、キューに入れる。お名前などの個人情報は受け取らない"""
import base64
import json
import os
import uuid

import boto3

sqs = boto3.client("sqs")
ITEMS = {"note": "ノート", "pen": "ペン", "tape": "マスキングテープ"}


def reply(status: int, body: dict) -> dict:
    return {
        "statusCode": status,
        "headers": {"content-type": "application/json; charset=utf-8"},
        "body": json.dumps(body, ensure_ascii=False),
    }


def handler(event, context):
    raw = event.get("body") or "{}"
    if event.get("isBase64Encoded"):
        raw = base64.b64decode(raw).decode("utf-8")
    try:
        order = json.loads(raw)
        item, count = order["item"], order["count"]
    except (ValueError, KeyError, TypeError):
        return reply(400, {"message": "item と count を指定してください"})
    if item not in ITEMS or type(count) is not int or not 1 <= count <= 10:
        return reply(400, {"message": "item は note・pen・tape、count は 1〜10 です"})
    order_id = uuid.uuid4().hex[:12]
    sqs.send_message(QueueUrl=os.environ["QUEUE_URL"],
                     MessageBody=json.dumps({"orderId": order_id, "item": item, "count": count}))
    print(json.dumps({"level": "INFO", "message": "注文を受け付け", "orderId": order_id}, ensure_ascii=False))
    return reply(202, {"orderId": order_id, "message": "注文を受け付けました"})
