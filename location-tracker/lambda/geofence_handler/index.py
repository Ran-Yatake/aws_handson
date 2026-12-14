"""EventBridge から届いたジオフェンスの出入りイベントを記録し、メールで通知する。

届くイベントの例（detail の部分）:
    {
      "EventType": "ENTER",                 # ENTER = 柵に入った / EXIT = 柵から出た
      "GeofenceId": "customer-a",
      "DeviceId": "delivery-01",
      "SampleTime": "2026-12-08T05:02:31.000Z",
      "Position": [139.756, 35.6735],       # [経度, 緯度] の順番に注意！
      "GeofenceProperties": {"name": "お客様A（日比谷公園）"}
    }
"""

import json
import os
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import boto3

TABLE_NAME = os.environ["TABLE_NAME"]
TOPIC_ARN = os.environ["TOPIC_ARN"]
RETENTION_DAYS = int(os.environ.get("RETENTION_DAYS", "30"))
JST = timezone(timedelta(hours=9))

table = boto3.resource("dynamodb").Table(TABLE_NAME)
sns = boto3.client("sns")

MESSAGES = {
    "ENTER": "{device} が {place} に到着しました",
    "EXIT": "{device} が {place} を出発しました",
}


def handler(event, context):
    print(json.dumps(event, ensure_ascii=False))
    detail = event["detail"]

    event_type = detail["EventType"]
    device_id = detail["DeviceId"]
    geofence_id = detail["GeofenceId"]
    # ジオフェンス登録時に付けた「名前」プロパティ。無ければ ID を使う
    geofence_name = (detail.get("GeofenceProperties") or {}).get("name", geofence_id)
    lon, lat = detail["Position"]

    # 1. DynamoDB に記録（30 日後に自動削除）
    table.put_item(
        Item={
            "deviceId": device_id,
            "sampleTime": detail["SampleTime"],
            "eventType": event_type,
            "geofenceId": geofence_id,
            "geofenceName": geofence_name,
            "lat": Decimal(str(lat)),
            "lon": Decimal(str(lon)),
            "expiresAt": int(time.time()) + RETENTION_DAYS * 24 * 60 * 60,
        }
    )

    # 2. メールで通知
    template = MESSAGES.get(event_type)
    if template is None:
        print(f"未対応のイベント種別です: {event_type}")
        return {"notified": False}

    text = template.format(device=device_id, place=geofence_name)
    sample_time = datetime.fromisoformat(detail["SampleTime"].replace("Z", "+00:00")).astimezone(JST)
    sns.publish(
        TopicArn=TOPIC_ARN,
        Subject=f"[配送トラッキング] {text}"[:100],  # 件名は 100 文字まで
        Message=(
            f"{text}\n\n"
            f"時刻: {sample_time:%Y-%m-%d %H:%M:%S}（日本時間）\n"
            f"位置: 緯度 {lat:.5f} / 経度 {lon:.5f}\n"
            f"地図: https://www.openstreetmap.org/?mlat={lat:.5f}&mlon={lon:.5f}#map=17/{lat:.5f}/{lon:.5f}"
        ),
    )
    print(f"通知しました: {text}")
    return {"notified": True}
