"""しおり堂の「メール通知係」「ポイント係」の代わり：キューから注文を受け取って表示する。

使い方（例）:
  python receive_orders.py --queue shioridou-stock-queue                 # 受け取って削除する（ロングポーリング 20 秒）
  python receive_orders.py --queue shioridou-stock-queue --no-delete     # 受け取るが削除しない（可視性タイムアウトの実験）
  python receive_orders.py --queue shioridou-stock-queue --wait 0 --rounds 10   # ショートポーリングを 10 回
  python receive_orders.py --queue shioridou-test.fifo                   # FIFO キューの順番を見る

★ 受信（ReceiveMessage）しただけでは、メッセージはキューから消えません。
  処理が終わったら、受信ハンドル（ReceiptHandle）を使って削除（DeleteMessage）します。
"""
import argparse
import json
import time

import boto3


def unwrap(body: str) -> tuple[dict | None, str]:
    """本文から注文を取り出す。SNS の封筒（raw でない配信）なら中身を取り出す"""
    try:
        data = json.loads(body)
    except json.JSONDecodeError:
        return None, "JSON ではない"
    if isinstance(data, dict) and data.get("Type") == "Notification" and "Message" in data:
        try:
            return json.loads(data["Message"]), "SNS の封筒つき（raw ではない）"
        except json.JSONDecodeError:
            return None, "SNS の封筒つき（中身が JSON ではない）"
    return (data if isinstance(data, dict) else None), "そのまま"


def main() -> None:
    p = argparse.ArgumentParser(description="キューから注文を受け取って表示する")
    p.add_argument("--queue", required=True, help="キューの名前（例: shioridou-mail-queue）")
    p.add_argument("--wait", type=int, default=20, help="受信の待ち時間（秒）。0 でショートポーリング、最大 20")
    p.add_argument("--rounds", type=int, default=5, help="受信をくり返す回数（既定 5）")
    p.add_argument("--max", type=int, default=10, help="1 回で受け取る最大数（1〜10）")
    p.add_argument("--visibility", type=int, default=None, help="この受信だけの可視性タイムアウト（秒）")
    p.add_argument("--no-delete", action="store_true", help="受け取っても削除しない")
    p.add_argument("--region", default="ap-northeast-1")
    args = p.parse_args()

    sqs = boto3.client("sqs", region_name=args.region)
    url = sqs.get_queue_url(QueueName=args.queue)["QueueUrl"]
    print(f"キュー: {args.queue}  待ち時間={args.wait} 秒  削除={'しない' if args.no_delete else 'する'}\n")

    total, empty = 0, 0
    for r in range(1, args.rounds + 1):
        kwargs = {
            "QueueUrl": url,
            "MaxNumberOfMessages": max(1, min(args.max, 10)),
            "WaitTimeSeconds": max(0, min(args.wait, 20)),
            "MessageAttributeNames": ["All"],
            "MessageSystemAttributeNames": ["ApproximateReceiveCount", "SentTimestamp", "MessageGroupId"],
        }
        if args.visibility is not None:
            kwargs["VisibilityTimeout"] = args.visibility
        started = time.time()
        msgs = sqs.receive_message(**kwargs).get("Messages", [])
        took = time.time() - started

        if not msgs:
            empty += 1
            print(f"[{r}] 空でした（{took:.1f} 秒待った）")
            continue

        print(f"[{r}] {len(msgs)} 件を受信（{took:.1f} 秒）")
        for m in msgs:
            order, how = unwrap(m["Body"])
            attrs = m.get("Attributes", {})
            mattrs = {k: v.get("StringValue") for k, v in m.get("MessageAttributes", {}).items()}
            group = f"  グループ={attrs['MessageGroupId']}" if "MessageGroupId" in attrs else ""
            if order and "order_id" in order:
                print(f"    {order['order_id']}  {order.get('book_id')}  {order.get('title')}  "
                      f"{order.get('amount', 0):,} 円  受信回数={attrs.get('ApproximateReceiveCount')}{group}")
            else:
                print(f"    （注文ではない）{m['Body'][:60]}  受信回数={attrs.get('ApproximateReceiveCount')}")
            print(f"        本文={how}  メッセージ属性={mattrs or 'なし'}")
            if not args.no_delete:
                sqs.delete_message(QueueUrl=url, ReceiptHandle=m["ReceiptHandle"])
        total += len(msgs)

    print(f"\n受信 {total} 件・空の応答 {empty} 回（空の応答も 1 リクエストとして数えられます）")
    if args.no_delete and total:
        print("削除していないので、可視性タイムアウトが過ぎると、またキューに現れます。")


if __name__ == "__main__":
    main()
