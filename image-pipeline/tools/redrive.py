"""SQS の DLQ（デッドレターキュー）を見る・元のキューに戻す（07 章）。

    python redrive.py status     # キューと DLQ のメッセージ数
    python redrive.py peek       # DLQ のメッセージの中身を少し見る（消さない）
    python redrive.py start      # DLQ のメッセージを、元のキュー（image-pipeline-feed）に戻す（redrive）

コンソールの「DLQ redrive の開始」と同じことを、API（StartMessageMoveTask）で行う。
"""
import argparse
import json
import time

import boto3

import stack_outputs

sqs = boto3.client("sqs", region_name=stack_outputs.REGION)


def queue_arn(url: str) -> str:
    return sqs.get_queue_attributes(QueueUrl=url, AttributeNames=["QueueArn"])["Attributes"]["QueueArn"]


def counts(url: str) -> str:
    a = sqs.get_queue_attributes(
        QueueUrl=url, AttributeNames=["ApproximateNumberOfMessages", "ApproximateNumberOfMessagesNotVisible"]
    )["Attributes"]
    return f"待機 {a['ApproximateNumberOfMessages']} 件 / 処理中 {a['ApproximateNumberOfMessagesNotVisible']} 件"


def status() -> None:
    for key in ("FeedQueueUrl", "FeedDlqUrl", "EventsDlqUrl"):
        url = stack_outputs.get(key)
        print(f"{url.rsplit('/', 1)[-1]:28} {counts(url)}")
    print("（数は「おおよそ」です。少し遅れて反映されます）")


def peek() -> None:
    # VisibilityTimeout=0 で受け取る → すぐに見える状態に戻る（消さない）
    res = sqs.receive_message(
        QueueUrl=stack_outputs.get("FeedDlqUrl"), MaxNumberOfMessages=5, VisibilityTimeout=0,
        AttributeNames=["ApproximateReceiveCount"],
    )
    msgs = res.get("Messages", [])
    if not msgs:
        print("DLQ は空です。")
    for m in msgs:
        body = json.loads(m["Body"])
        print(f"- {m['MessageId']}  受信回数={m['Attributes']['ApproximateReceiveCount']}")
        print(f"    imageId={body.get('imageId')}  title={body.get('title')}  type={body.get('type')}")


def start() -> None:
    dlq_arn = queue_arn(stack_outputs.get("FeedDlqUrl"))
    source_arn = queue_arn(stack_outputs.get("FeedQueueUrl"))
    # DestinationArn を省くと「元のキュー」に戻る。ここでは分かりやすく明示する
    task = sqs.start_message_move_task(SourceArn=dlq_arn, DestinationArn=source_arn)
    print(f"redrive を開始しました: {task['TaskHandle'][:40]}...")
    for _ in range(30):
        time.sleep(2)
        tasks = sqs.list_message_move_tasks(SourceArn=dlq_arn, MaxResults=1).get("Results", [])
        if not tasks:
            continue
        t = tasks[0]
        print(f"  状態={t['Status']}  移した数={t.get('ApproximateNumberOfMessagesMoved', 0)}"
              f" / {t.get('ApproximateNumberOfMessagesToMove', '?')}")
        if t["Status"] in ("COMPLETED", "FAILED", "CANCELLED"):
            if t.get("FailureReason"):
                print(f"  失敗の理由: {t['FailureReason']}")
            break
    status()


def main() -> None:
    parser = argparse.ArgumentParser(description="DLQ を見る・戻す")
    parser.add_argument("cmd", choices=["status", "peek", "start"])
    args = parser.parse_args()
    {"status": status, "peek": peek, "start": start}[args.cmd]()


if __name__ == "__main__":
    main()
