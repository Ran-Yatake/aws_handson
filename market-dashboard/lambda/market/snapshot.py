"""ダッシュボードを開いた瞬間の「最新の状態」を返す API（Lambda の関数 URL から呼ばれる）。

リアルタイム配信（AppSync Events）は「これから起きること」しか届かないので、
開いたときの初期表示だけは DynamoDB から読んで返す。
"""

import json
import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import boto3
from boto3.dynamodb.conditions import Key

JST = timezone(timedelta(hours=9))
MAX_ALERTS = 20

dynamodb = boto3.resource("dynamodb")
latest_table = dynamodb.Table(os.environ["LATEST_TABLE"])
alerts_table = dynamodb.Table(os.environ["ALERTS_TABLE"])


def to_json(value):
    """DynamoDB の Decimal を、JSON にできる int / float に戻す。"""
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    raise TypeError(type(value))


def handler(event, context):
    # 最新値：銘柄は数件しかないので Scan で全部読む（件数が多い本番では避ける）
    latest = sorted(latest_table.scan()["Items"], key=lambda i: i["symbol"])

    # アラート：今日 → 昨日の順に、新しいものから最大 20 件
    alerts = []
    today = datetime.now(JST)
    for day in (today, today - timedelta(days=1)):
        res = alerts_table.query(
            KeyConditionExpression=Key("day").eq(day.strftime("%Y-%m-%d")),
            ScanIndexForward=False,  # ソートキーの降順 = 新しい順
            Limit=MAX_ALERTS - len(alerts),
        )
        alerts += res["Items"]
        if len(alerts) >= MAX_ALERTS:
            break

    return {
        "statusCode": 200,
        "headers": {"content-type": "application/json; charset=utf-8"},
        "body": json.dumps({"latest": latest, "alerts": alerts}, ensure_ascii=False, default=to_json),
    }
