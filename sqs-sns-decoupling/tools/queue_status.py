"""しおり堂のキューの様子を一覧で見る（読むだけ）。

使い方（例）:
  python queue_status.py                 # 1 回だけ表示
  python queue_status.py --watch 5       # 5 秒ごとに表示しなおす（Ctrl+C で終わり）
  python queue_status.py --prefix sqs-sns-decoupling   # CDK で作ったキューだけ

表示する数（ApproximateNumberOf…）は「おおよその数」です。数秒〜1 分ほど遅れることがあります。
"""
import argparse
import json
import time
from datetime import datetime

import boto3

DEFAULT_PREFIXES = ["shioridou", "sqs-sns-decoupling"]


def human(seconds: str) -> str:
    s = int(seconds)
    if s % 86400 == 0:
        return f"{s // 86400}日"
    if s % 3600 == 0:
        return f"{s // 3600}時間"
    if s % 60 == 0 and s >= 60:
        return f"{s // 60}分"
    return f"{s}秒"


def list_queue_urls(sqs, prefixes: list[str]) -> list[str]:
    urls = []
    for prefix in prefixes:
        for page in sqs.get_paginator("list_queues").paginate(QueueNamePrefix=prefix):
            urls.extend(page.get("QueueUrls", []))
    return sorted(set(urls), key=lambda u: u.rsplit("/", 1)[-1])


def show(sqs, prefixes: list[str]) -> None:
    urls = list_queue_urls(sqs, prefixes)
    print(f"■ {datetime.now():%H:%M:%S}  キュー {len(urls)} 個")
    if not urls:
        print("  （見つかりません。リージョンと名前の先頭を確認してください）")
        return
    print(f"  {'キューの名前':<34}{'待機中':>6}{'処理中':>6}{'遅延':>5}  {'可視性':>6} {'保持':>5} {'待受':>4}  DLQ（最大受信回数）")
    for url in urls:
        a = sqs.get_queue_attributes(QueueUrl=url, AttributeNames=["All"])["Attributes"]
        name = url.rsplit("/", 1)[-1]
        dlq = "-"
        if "RedrivePolicy" in a:
            rp = json.loads(a["RedrivePolicy"])
            dlq = f"{rp['deadLetterTargetArn'].split(':')[-1]}（{rp['maxReceiveCount']}）"
        print(f"  {name:<34}{a.get('ApproximateNumberOfMessages', '?'):>6}"
              f"{a.get('ApproximateNumberOfMessagesNotVisible', '?'):>6}"
              f"{a.get('ApproximateNumberOfMessagesDelayed', '?'):>5}  "
              f"{human(a['VisibilityTimeout']):>6} {human(a['MessageRetentionPeriod']):>5} "
              f"{a.get('ReceiveMessageWaitTimeSeconds', '0'):>3}秒  {dlq}")


def main() -> None:
    p = argparse.ArgumentParser(description="キューのメッセージ数を一覧で見る（読むだけ）")
    p.add_argument("--prefix", action="append", help="キューの名前の先頭（くり返し指定可）")
    p.add_argument("--watch", type=int, default=0, help="この秒数ごとに表示しなおす（0 なら 1 回だけ）")
    p.add_argument("--region", default="ap-northeast-1")
    args = p.parse_args()

    sqs = boto3.client("sqs", region_name=args.region)
    prefixes = args.prefix or DEFAULT_PREFIXES
    print("待機中＝受信できる数　処理中＝受信されて可視性タイムアウト中の数　遅延＝配信の遅延中の数\n")
    try:
        while True:
            show(sqs, prefixes)
            if args.watch <= 0:
                break
            time.sleep(max(args.watch, 2))
            print()
    except KeyboardInterrupt:
        print("\n終わります。")


if __name__ == "__main__":
    main()
