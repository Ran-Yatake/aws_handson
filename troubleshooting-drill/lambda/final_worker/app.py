"""つばめ文具店：キューの注文から控えを作り、S3 に置く"""
import json
import os

import boto3

s3 = boto3.client("s3")


def handler(event, context):
    for record in event["Records"]:
        order = json.loads(record["body"])
        key = f"receipts/{order['orderId']}.json"
        try:
            s3.put_object(Bucket=os.environ["BUCKET_NAME"], Key=key, ContentType="application/json",
                          Body=json.dumps(order, ensure_ascii=False).encode("utf-8"))
        except Exception as e:
            print(json.dumps({"level": "ERROR", "message": "控えを保存できませんでした", "key": key, "error": str(e)},
                             ensure_ascii=False))
            raise
        print(json.dumps({"level": "INFO", "message": "控えを保存", "key": key}, ensure_ascii=False))
