"""まつぼっくり弁当：注文の伝票を 1 枚キューに入れ、厨房のプリンター 2 台で印刷する（練習用の模擬装置）

{"slip": "A-001"} を受け取り、約 30 秒の間に、その伝票が何回印刷されたかを返す。
"""
import json
import os
import threading
import time

import boto3

sqs = boto3.client("sqs")
QUEUE_URL = os.environ["QUEUE_URL"]
PRINT_SECONDS = float(os.environ.get("PRINT_SECONDS", "8"))  # 1 枚の印刷にかかる時間
OPEN_SECONDS = float(os.environ.get("OPEN_SECONDS", "24"))  # この時間を過ぎたら、新しい印刷を始めない


def log(message: str, **fields) -> None:
    print(json.dumps({"level": "INFO", "message": message, **fields}, ensure_ascii=False))


def printer(name: str, started: float, printed: list) -> None:
    while time.monotonic() - started < OPEN_SECONDS:
        messages = sqs.receive_message(
            QueueUrl=QUEUE_URL,
            MaxNumberOfMessages=1,
            WaitTimeSeconds=1,
            MessageSystemAttributeNames=["ApproximateReceiveCount"],
        ).get("Messages", [])
        for m in messages:
            slip = json.loads(m["Body"])["slip"]
            second = round(time.monotonic() - started, 1)
            log("印刷開始", printer=name, slip=slip, second=second, messageId=m["MessageId"],
                receiveCount=m["Attributes"]["ApproximateReceiveCount"])
            printed.append({"printer": name, "slip": slip, "second": second})
            time.sleep(PRINT_SECONDS)
            sqs.delete_message(QueueUrl=QUEUE_URL, ReceiptHandle=m["ReceiptHandle"])
            log("印刷完了", printer=name, slip=slip, second=round(time.monotonic() - started, 1))


def handler(event, context):
    slip = str((event or {}).get("slip") or "A-001")[:40]
    sqs.send_message(QueueUrl=QUEUE_URL, MessageBody=json.dumps({"slip": slip}))
    log("注文を受け付け", slip=slip)
    printed: list = []
    started = time.monotonic()
    threads = [threading.Thread(target=printer, args=(n, started, printed)) for n in ("printer-1", "printer-2")]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    mine = [p for p in printed if p["slip"] == slip]
    return {"slip": slip, "printedCount": len(mine), "prints": mine}
