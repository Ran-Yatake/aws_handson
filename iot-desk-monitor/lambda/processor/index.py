"""Kinesis Data Streams から届いたセンサー値を DynamoDB に保存し、CO2 が高ければ SNS で通知する。

処理の流れ（1 回の呼び出しで最大 100 件のレコードがまとめて届く）:
  1. レコードの data（base64）をデコードして JSON に戻す
  2. DynamoDB に 1 件ずつ保存する（7 日後に TTL で自動削除）
  3. CO2 の値でアラート状態を判定し、状態が変わったときだけ SNS に通知する
"""

import base64
import json
import os
import time
from decimal import Decimal

import boto3

TABLE_NAME = os.environ["TABLE_NAME"]
TOPIC_ARN = os.environ["TOPIC_ARN"]
CO2_ALERT_PPM = float(os.environ.get("CO2_ALERT_PPM", "1000"))
CO2_RECOVER_PPM = float(os.environ.get("CO2_RECOVER_PPM", "800"))
RETENTION_DAYS = int(os.environ.get("RETENTION_DAYS", "7"))

table = boto3.resource("dynamodb").Table(TABLE_NAME)
sns = boto3.client("sns")


def handler(event, context):
    records = event.get("Records", [])
    print(f"受信したレコード数: {len(records)}")

    latest_co2 = {}  # deviceId -> そのバッチで最後の CO2 値

    with table.batch_writer() as batch:
        for record in records:
            # 1. base64 → bytes → 文字列 → dict
            payload = base64.b64decode(record["kinesis"]["data"])
            message = json.loads(payload)

            # 2. DynamoDB に保存する項目を組み立てる
            item = to_item(message)
            batch.put_item(Item=item)
            latest_co2[item["deviceId"]] = float(item["co2"])

    # 3. デバイスごとに CO2 を判定
    for device_id, co2 in latest_co2.items():
        check_co2(device_id, co2)

    return {"processed": len(records)}


def to_item(message):
    """IoT ルールが付けた deviceId / receivedAt を含むメッセージを DynamoDB の項目に変換する。"""
    ts = int(message.get("ts") or message["receivedAt"])
    return {
        "deviceId": message["deviceId"],
        "ts": ts,
        # DynamoDB は float を受け付けないので Decimal に変換する
        "temperature": Decimal(str(message["temperature"])),
        "humidity": Decimal(str(message["humidity"])),
        "co2": Decimal(str(message["co2"])),
        "receivedAt": int(message["receivedAt"]),
        "expiresAt": int(time.time()) + RETENTION_DAYS * 24 * 60 * 60,
    }


def check_co2(device_id, co2):
    """しきい値を 2 つ使う（ヒステリシス）ことで、1000ppm 付近で通知がばたつくのを防ぐ。"""
    if co2 > CO2_ALERT_PPM:
        alerting = True
    elif co2 < CO2_RECOVER_PPM:
        alerting = False
    else:
        return  # 800〜1000ppm は今の状態を維持

    # アラート状態は「deviceId#alert / ts=0」という特別な項目に記録する。
    # ReturnValues=UPDATED_OLD で「更新前の値」が返るので、状態が変わったかどうかが分かる。
    response = table.update_item(
        Key={"deviceId": f"{device_id}#alert", "ts": 0},
        UpdateExpression="SET alerting = :a, co2 = :c",
        ExpressionAttributeValues={":a": alerting, ":c": Decimal(str(co2))},
        ReturnValues="UPDATED_OLD",
    )
    was_alerting = response.get("Attributes", {}).get("alerting", False)

    if alerting and not was_alerting:
        notify(
            f"[デスク環境モニター] {device_id} の CO2 が高くなっています",
            f"CO2 が {co2:,.0f} ppm になりました。窓を開けて換気しましょう！",
        )
    elif not alerting and was_alerting:
        notify(
            f"[デスク環境モニター] {device_id} の CO2 が下がりました",
            f"CO2 が {co2:,.0f} ppm まで下がりました。換気ありがとうございます。",
        )


def notify(subject, message):
    print(f"SNS に通知: {subject}")
    sns.publish(TopicArn=TOPIC_ARN, Subject=subject, Message=message)
