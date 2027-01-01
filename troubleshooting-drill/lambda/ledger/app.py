"""ひだまり町内会：S3 の帳簿を読んで、残高を出す。中身はログに出さない"""
import csv
import io
import json
import os

import boto3

s3 = boto3.client("s3")
KEY = "ledger/2026-04.csv"


def handler(event, context):
    try:
        body = s3.get_object(Bucket=os.environ["BUCKET_NAME"], Key=KEY)["Body"].read().decode("utf-8")
    except Exception as e:
        print(json.dumps({"level": "ERROR", "message": "帳簿を読めませんでした", "key": KEY,
                          "errorType": type(e).__name__, "error": str(e)}, ensure_ascii=False))
        return {"ok": False, "message": "帳簿を開けませんでした"}
    balance = sum(int(r["yen"]) for r in csv.DictReader(io.StringIO(body)))
    print(json.dumps({"level": "INFO", "message": "帳簿を読みました", "key": KEY}, ensure_ascii=False))
    return {"ok": True, "month": "2026-04", "balance": balance}
