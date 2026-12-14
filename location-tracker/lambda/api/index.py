"""地図ダッシュボード用 API。

    GET /positions?deviceId=delivery-01&minutes=60  … トラッカーに保存された位置の履歴
    GET /geofences                                  … 登録済みのジオフェンス
    GET /events?deviceId=delivery-01                … 到着・出発イベント（新しい順）

座標は Amazon Location に合わせて [経度, 緯度] の順で返す。
"""

import json
import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import boto3
from boto3.dynamodb.conditions import Key

TABLE_NAME = os.environ["TABLE_NAME"]
TRACKER_NAME = os.environ["TRACKER_NAME"]
COLLECTION_NAME = os.environ["COLLECTION_NAME"]
MAX_MINUTES = 24 * 60
MAX_POSITIONS = 1000

geo = boto3.client("location")
table = boto3.resource("dynamodb").Table(TABLE_NAME)


def handler(event, context):
    path = event.get("rawPath", "")
    params = event.get("queryStringParameters") or {}
    try:
        if path.endswith("/positions"):
            return response(200, get_positions(params))
        if path.endswith("/geofences"):
            return response(200, get_geofences())
        if path.endswith("/events"):
            return response(200, get_events(params))
        return response(404, {"message": f"{path} は存在しません"})
    except ValueError as err:
        return response(400, {"message": str(err)})


def get_positions(params):
    device_id = params.get("deviceId", "delivery-01")
    try:
        minutes = min(max(int(params.get("minutes", "60")), 1), MAX_MINUTES)
    except ValueError:
        raise ValueError("minutes には数値を指定してください")

    start = datetime.now(timezone.utc) - timedelta(minutes=minutes)
    positions = []
    kwargs = {"TrackerName": TRACKER_NAME, "DeviceId": device_id, "StartTimeInclusive": start}
    # 結果が多いときは NextToken で続きを取得する（ページング）
    while len(positions) < MAX_POSITIONS:
        result = geo.get_device_position_history(**kwargs)
        positions.extend(
            {"position": p["Position"], "sampleTime": p["SampleTime"].isoformat()}
            for p in result["DevicePositions"]
        )
        if "NextToken" not in result:
            break
        kwargs["NextToken"] = result["NextToken"]

    positions.sort(key=lambda p: p["sampleTime"])
    return {"deviceId": device_id, "minutes": minutes, "count": len(positions), "positions": positions}


def get_geofences():
    geofences = []
    for page in geo.get_paginator("list_geofences").paginate(CollectionName=COLLECTION_NAME):
        for entry in page["Entries"]:
            geofences.append(
                {
                    "id": entry["GeofenceId"],
                    "name": (entry.get("GeofenceProperties") or {}).get("name", entry["GeofenceId"]),
                    "geometry": entry["Geometry"],  # {"Circle": {"Center": [経度, 緯度], "Radius": 150}} など
                }
            )
    return {"count": len(geofences), "geofences": geofences}


def get_events(params):
    device_id = params.get("deviceId", "delivery-01")
    result = table.query(
        KeyConditionExpression=Key("deviceId").eq(device_id),
        ScanIndexForward=False,  # 新しい順
        Limit=50,
    )
    return {"deviceId": device_id, "count": len(result["Items"]), "events": result["Items"]}


def response(status, body):
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json; charset=utf-8"},
        "body": json.dumps(body, ensure_ascii=False, default=_default),
    }


def _default(value):
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, datetime):
        return value.isoformat()
    raise TypeError(f"JSON に変換できない型: {type(value)}")
