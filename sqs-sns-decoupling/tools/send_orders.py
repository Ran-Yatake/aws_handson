"""しおり堂の「注文受付」の代わり：架空の注文を SQS のキュー、または SNS のトピックに送る。

使い方（例）:
  python send_orders.py --queue shioridou-stock-queue --count 5
  python send_orders.py --queue shioridou-stock-queue --count 20 --fail 2     # 2 件はわざと失敗する本（BK-999）
  python send_orders.py --queue shioridou-test.fifo --count 10 --group shelf-A  # FIFO キュー
  python send_orders.py --queue shioridou-test.fifo --count 3 --duplicate      # 同じ注文を 2 回ずつ送る
  python send_orders.py --topic shioridou-order-events --count 10              # SNS トピックに発行（06 章）

注文の本文は JSON です。メッセージ属性として amount（Number）と member（String）も付けます
（06 章の「メッセージフィルタリング」で使います）。
"""
import argparse
import json
import random
import sys
from datetime import datetime, timedelta, timezone

import boto3

JST = timezone(timedelta(hours=9))

# 架空の本（タイトル・価格はすべて架空）
BOOKS = [
    ("BK-101", "雨の日の図書館", 1200),
    ("BK-102", "ねこと月夜の文房具店", 980),
    ("BK-103", "はじめての天体観測ノート", 2400),
    ("BK-104", "港町しおり日記", 650),
    ("BK-105", "古地図でめぐる架空の町", 5800),
]
FAIL_BOOK = ("BK-999", "（わざと失敗する本）", 1500)


def make_orders(count: int, fail: int, start: int, seed: int | None) -> list[dict]:
    rnd = random.Random(seed)
    fail_positions = set(rnd.sample(range(count), min(fail, count))) if fail else set()
    orders = []
    for i in range(count):
        book_id, title, price = FAIL_BOOK if i in fail_positions else rnd.choice(BOOKS)
        qty = rnd.choice([1, 1, 1, 2])
        orders.append({
            "order_id": f"SO-{start + i:04d}",
            "book_id": book_id,
            "title": title,
            "qty": qty,
            "amount": price * qty,
            "member": rnd.random() < 0.6,  # 6 割くらいが会員
            "ordered_at": datetime.now(JST).isoformat(timespec="seconds"),
        })
    return orders


def sqs_attributes(order: dict) -> dict:
    return {
        "amount": {"DataType": "Number", "StringValue": str(order["amount"])},
        "member": {"DataType": "String", "StringValue": "true" if order["member"] else "false"},
    }


def send_to_queue(sqs, queue_name: str, orders: list[dict], group: str) -> int:
    url = sqs.get_queue_url(QueueName=queue_name)["QueueUrl"]
    fifo = queue_name.endswith(".fifo")
    sent = 0
    # SendMessageBatch は 1 回に 10 件まで（リクエストの回数＝料金を減らせる）
    for i in range(0, len(orders), 10):
        entries = []
        for j, order in enumerate(orders[i:i + 10]):
            entry = {
                "Id": f"m{j}",
                "MessageBody": json.dumps(order, ensure_ascii=False),
                "MessageAttributes": sqs_attributes(order),
            }
            if fifo:
                entry["MessageGroupId"] = group
                # 重複排除 ID は注文番号にする（同じ注文番号は 5 分間、1 回しか入らない）
                entry["MessageDeduplicationId"] = order["order_id"]
            entries.append(entry)
        res = sqs.send_message_batch(QueueUrl=url, Entries=entries)
        sent += len(res.get("Successful", []))
        for f in res.get("Failed", []):
            print(f"  ! 送信に失敗: {f.get('Id')} {f.get('Code')} {f.get('Message')}")
    return sent


def find_topic_arn(sns, topic_name: str) -> str:
    for page in sns.get_paginator("list_topics").paginate():
        for t in page["Topics"]:
            if t["TopicArn"].split(":")[-1] == topic_name:
                return t["TopicArn"]
    raise SystemExit(f"トピック {topic_name} が見つかりません（リージョンと名前を確認してください）")


def publish_to_topic(sns, topic_name: str, orders: list[dict], group: str) -> int:
    arn = find_topic_arn(sns, topic_name)
    fifo = topic_name.endswith(".fifo")
    for order in orders:
        kwargs = {
            "TopicArn": arn,
            "Subject": f"しおり堂 注文 {order['order_id']}",
            "Message": json.dumps(order, ensure_ascii=False),
            "MessageAttributes": sqs_attributes(order),
        }
        if fifo:
            kwargs["MessageGroupId"] = group
            kwargs["MessageDeduplicationId"] = order["order_id"]
        sns.publish(**kwargs)
    return len(orders)


def main() -> None:
    p = argparse.ArgumentParser(description="架空の注文を SQS キュー／SNS トピックに送る")
    dest = p.add_mutually_exclusive_group(required=True)
    dest.add_argument("--queue", help="送り先のキューの名前（例: shioridou-stock-queue）")
    dest.add_argument("--topic", help="発行先のトピックの名前（例: shioridou-order-events）")
    p.add_argument("--count", type=int, default=5, help="注文の数（既定 5）")
    p.add_argument("--fail", type=int, default=0, help="そのうち、わざと失敗する本（BK-999）にする数")
    p.add_argument("--start", type=int, default=1, help="注文番号の始まり（既定 1 → SO-0001）")
    p.add_argument("--group", default="shelf-A", help="FIFO のときのメッセージグループ ID（既定 shelf-A）")
    p.add_argument("--duplicate", action="store_true", help="同じ注文を 2 回ずつ送る（重複排除の実験）")
    p.add_argument("--seed", type=int, default=None, help="乱数の種（同じ注文を作り直したいとき）")
    p.add_argument("--region", default="ap-northeast-1")
    p.add_argument("--quiet", action="store_true", help="1 件ずつの表示をしない")
    args = p.parse_args()

    if args.count < 1 or args.count > 1000:
        sys.exit("--count は 1〜1000 にしてください")

    orders = make_orders(args.count, args.fail, args.start, args.seed)
    if args.duplicate:
        orders = [o for o in orders for _ in range(2)]

    if not args.quiet:
        for o in orders:
            mark = "  ← わざと失敗" if o["book_id"] == FAIL_BOOK[0] else ""
            print(f"  {o['order_id']}  {o['book_id']}  {o['title']} ×{o['qty']}  "
                  f"{o['amount']:>6,} 円  会員={'はい' if o['member'] else 'いいえ'}{mark}")

    if args.queue:
        n = send_to_queue(boto3.client("sqs", region_name=args.region), args.queue, orders, args.group)
        print(f"\nキュー {args.queue} に {n} 件を送りました。")
    else:
        n = publish_to_topic(boto3.client("sns", region_name=args.region), args.topic, orders, args.group)
        print(f"\nトピック {args.topic} に {n} 件を発行しました。")


if __name__ == "__main__":
    main()
