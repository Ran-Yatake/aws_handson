"""ダッシュボード用 API: GET /readings?deviceId=desk-01&minutes=60

DynamoDB から「指定したデバイスの、直近 N 分のデータ」を取得して JSON で返す。
"""

import json
import os
import time
from decimal import Decimal

import boto3
from boto3.dynamodb.conditions import Key

TABLE_NAME = os.environ["TABLE_NAME"]
MAX_MINUTES = 24 * 60

table = boto3.resource("dynamodb").Table(TABLE_NAME)


def handler(event, context):
    params = event.get("queryStringParameters") or {}
    device_id = params.get("deviceId", "desk-01")
    try:
        minutes = min(max(int(params.get("minutes", "60")), 1), MAX_MINUTES)
    except ValueError:
        return response(400, {"message": "minutes には数値を指定してください"})

    since_ms = int((time.time() - minutes * 60) * 1000)

    # パーティションキーで絞り込み、ソートキー（ts）の範囲で取り出す = Query
    # Scan（全件読み取り）を使わないのが DynamoDB のポイント
    items = []
    kwargs = {
        "KeyConditionExpression": Key("deviceId").eq(device_id) & Key("ts").gte(since_ms),
        "ScanIndexForward": True,  # 古い順
    }
    while True:
        result = table.query(**kwargs)
        items.extend(result["Items"])
        if "LastEvaluatedKey" not in result:
            break
        kwargs["ExclusiveStartKey"] = result["LastEvaluatedKey"]

    readings = [
        {
            "ts": int(i["ts"]),
            "temperature": float(i["temperature"]),
            "humidity": float(i["humidity"]),
            "co2": float(i["co2"]),
        }
        for i in items
    ]
    return response(200, {"deviceId": device_id, "minutes": minutes, "count": len(readings), "readings": readings})


def response(status, body):
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json; charset=utf-8"},
        "body": json.dumps(body, ensure_ascii=False, default=_default),
    }


def _default(value):
    if isinstance(value, Decimal):
        return float(value)
    raise TypeError(f"JSON に変換できない型: {type(value)}")
