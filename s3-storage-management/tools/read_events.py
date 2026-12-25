"""S3 のイベント通知を SQS のキューから受け取って表示し、キューから消す（06 章）。

使い方:
  python read_events.py --queue namioto-upload-queue
  python read_events.py --queue namioto-upload-queue --wait 60
"""
import argparse
import json
import sys
import time
from urllib.parse import unquote_plus

import boto3
from botocore.exceptions import BotoCoreError, ClientError


def describe(body):
    """通知の本文（JSON の文字列）を、読みやすい行のリストにする"""
    data = json.loads(body)
    if data.get("Event") == "s3:TestEvent":
        return ["テスト通知 s3:TestEvent（イベント通知を設定したときに S3 が送るもの）"]
    lines = []
    for r in data.get("Records", []):
        obj = r["s3"]["object"]
        key = unquote_plus(obj["key"])  # キーは URL エンコードされて届く
        lines.append(f"{r['eventTime']}  {r['eventName']}  {key}  {obj.get('size', 0):,} B")
    return lines or ["S3 のイベントではないメッセージ"]


def main():
    p = argparse.ArgumentParser(description="S3 のイベント通知を読む")
    p.add_argument("--queue", default="namioto-upload-queue")
    p.add_argument("--wait", type=int, default=30, help="待つ秒数")
    p.add_argument("--region", default="ap-northeast-1")
    args = p.parse_args()

    sqs = boto3.client("sqs", region_name=args.region)
    try:
        url = sqs.get_queue_url(QueueName=args.queue)["QueueUrl"]
        count, end = 0, time.time() + args.wait
        while (left := end - time.time()) > 0:
            res = sqs.receive_message(QueueUrl=url, MaxNumberOfMessages=10, WaitTimeSeconds=max(1, min(20, int(left))))
            for m in res.get("Messages", []):
                for line in describe(m["Body"]):
                    print(line)
                sqs.delete_message(QueueUrl=url, ReceiptHandle=m["ReceiptHandle"])
                count += 1
        print(f"{count} 件の通知を受け取りました。")
    except (BotoCoreError, ClientError) as e:
        sys.exit(f"エラー: {e}")


if __name__ == "__main__":
    main()
