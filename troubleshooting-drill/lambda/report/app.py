"""潮騒資料館：S3 の来館者数の表を読んで、合計を出す"""
import csv
import io
import json
import os

import boto3
from botocore.config import Config

# 待ち時間を短くして、つながらないことが早く分かるようにしている
s3 = boto3.client("s3", config=Config(connect_timeout=2, read_timeout=4, retries={"total_max_attempts": 1}))
KEY = "2026/visitors.csv"


def handler(event, context):
    print(json.dumps({"level": "INFO", "message": "集計開始", "key": KEY}, ensure_ascii=False))
    try:
        body = s3.get_object(Bucket=os.environ["BUCKET_NAME"], Key=KEY)["Body"].read().decode("utf-8")
    except Exception as e:
        print(json.dumps({"level": "ERROR", "message": "表を読めませんでした", "key": KEY,
                          "errorType": type(e).__name__, "error": str(e)}, ensure_ascii=False))
        return {"ok": False, "message": "集計できませんでした"}
    total = sum(int(r["visitors"]) for r in csv.DictReader(io.StringIO(body)))
    print(json.dumps({"level": "INFO", "message": "集計完了", "total": total}, ensure_ascii=False))
    return {"ok": True, "year": 2026, "total": total}
