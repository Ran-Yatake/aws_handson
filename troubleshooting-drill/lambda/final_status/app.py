"""つばめ文具店：注文の控えを返す。GET /orders/{id}"""
import json
import os
import re

import boto3
from botocore.exceptions import ClientError

s3 = boto3.client("s3")


def reply(status: int, body: dict) -> dict:
    return {
        "statusCode": status,
        "headers": {"content-type": "application/json; charset=utf-8"},
        "body": json.dumps(body, ensure_ascii=False),
    }


def handler(event, context):
    order_id = (event.get("pathParameters") or {}).get("id", "")
    if not re.fullmatch(r"[0-9a-f]{12}", order_id):
        return reply(400, {"message": "注文番号の形が違います"})
    key = f"{os.environ['READ_PREFIX']}{order_id}.json"
    try:
        body = s3.get_object(Bucket=os.environ["BUCKET_NAME"], Key=key)["Body"].read()
    except ClientError as e:
        code = e.response["Error"]["Code"]
        print(json.dumps({"level": "WARN", "message": "控えを読めませんでした", "key": key, "code": code},
                         ensure_ascii=False))
        if code == "NoSuchKey":
            return reply(404, {"message": "控えがまだありません"})
        return reply(500, {"message": "控えを確認できませんでした"})
    return reply(200, {"status": "ready", "receipt": json.loads(body)})
