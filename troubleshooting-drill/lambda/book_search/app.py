"""こもれび文庫：本の検索。{"bookId": "B-001"} か {"shelf": "ehon"} を受け取る"""
import json
import os

import boto3
from boto3.dynamodb.conditions import Key

table = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])


def find(event: dict) -> list:
    if event.get("bookId"):
        item = table.get_item(Key={"bookId": event["bookId"]}).get("Item")
        return [item] if item else []
    shelf = event.get("shelf") or "ehon"
    return table.query(IndexName="byShelf", KeyConditionExpression=Key("shelf").eq(shelf))["Items"]


def handler(event, context):
    event = event or {}
    try:
        books = find(event)
    except Exception as e:
        print(json.dumps({"level": "ERROR", "message": "検索に失敗", "request": event, "error": str(e)}, ensure_ascii=False))
        return {"ok": False, "message": "検索できませんでした。時間をおいて、もう一度お試しください。"}
    print(json.dumps({"level": "INFO", "message": "検索", "request": event, "count": len(books)}, ensure_ascii=False))
    return {"ok": True, "books": books}
