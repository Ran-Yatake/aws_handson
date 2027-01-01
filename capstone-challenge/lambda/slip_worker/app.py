"""ほたる市民ホール：受付票の係（案 A の模範解答）

SQS から予約番号を受け取り、その予約に「受付票ができた」印（slipStatus=ready）を付ける。
本物の印刷はしない（学習用）。同じメッセージが 2 回届いても、結果は同じになる（冪等）。

環境変数:
  TABLE_NAME  DynamoDB のテーブル名（必須）
  FAIL_MODE   on にすると、必ず失敗する（07 章の障害カード 4 で使う）
"""
import json
import os

import boto3
from botocore.exceptions import ClientError

_table = None


def table():
    global _table
    if _table is None:
        _table = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])
    return _table


def make_slip(reservation_id: str) -> str:
    if os.environ.get("FAIL_MODE") == "on":
        raise RuntimeError("プリンターの紙切れ（わざと起こした障害）")
    try:
        table().update_item(
            Key={"pk": f"RESERVATION#{reservation_id}", "sk": "DETAIL"},
            UpdateExpression="SET slipStatus = :r",
            ConditionExpression="attribute_exists(pk)",  # キャンセル済みの予約を、作り直してしまわない
            ExpressionAttributeValues={":r": "ready"},
        )
        return "受付票を用意しました"
    except ClientError as e:
        if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
            return "予約がもうないので、何もしません"
        raise


def handler(event, context):
    failures = []
    for record in event.get("Records", []):
        try:
            reservation_id = json.loads(record["body"])["reservationId"]
            print(json.dumps({"message": make_slip(reservation_id), "reservation": reservation_id[:10] + "…"},
                             ensure_ascii=False))
        except Exception as e:
            print(json.dumps({"level": "ERROR", "message": "受付票を用意できませんでした",
                              "messageId": record.get("messageId"), "error": f"{type(e).__name__}: {e}"},
                             ensure_ascii=False))
            failures.append({"itemIdentifier": record["messageId"]})
    return {"batchItemFailures": failures}  # 失敗したものだけを、キューに戻す
