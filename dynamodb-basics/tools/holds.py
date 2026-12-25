"""「取り置き」（status = HOLD）を作る・見る。期限 expiresAt は TTL の実験に使う。

使い方:
  python holds.py add --minutes 1 --count 3    # 1 分後に期限が切れる取り置きを 3 件
  python holds.py add --minutes 10080          # 7 日後に期限が切れる取り置きを 1 件
  python holds.py list                         # 残っている取り置きと、期限切れを除いた取り置き
"""
import argparse
import time
from datetime import datetime

import boto3
from boto3.dynamodb.conditions import Attr, Key

import shopdata as sd

CUSTOMER = "C-HOLD"


def add(table, minutes: int, count: int) -> None:
    now = int(time.time())  # Unix エポック秒（ミリ秒ではない）
    for i in range(count):
        item = {
            "customerId": CUSTOMER,
            "orderId": f"{datetime.now():%Y%m%d-%H%M%S}-{i + 1}",
            "status": "HOLD", "amount": 480,
            "expiresAt": now + minutes * 60,  # 数値型（N）で入れる
        }
        table.put_item(Item=item)
        print(f"取り置き {item['orderId']}  期限 {datetime.fromtimestamp(item['expiresAt']):%m/%d %H:%M:%S}"
              f"（expiresAt = {item['expiresAt']}）")


def show(table) -> None:
    now = int(time.time())
    key = Key("customerId").eq(CUSTOMER)
    items = table.query(KeyConditionExpression=key)["Items"]
    print(f"テーブルに残っている取り置き: {len(items)} 件")
    for it in items:
        mark = "期限切れ（まだ消えていない）" if it["expiresAt"] <= now else "有効"
        print(f"  {it['orderId']}  期限 {datetime.fromtimestamp(int(it['expiresAt'])):%m/%d %H:%M:%S}  {mark}")
    valid = table.query(KeyConditionExpression=key, FilterExpression=Attr("expiresAt").gt(now))["Count"]
    print(f"フィルターで期限切れを除いた取り置き: {valid} 件 ← アプリの画面に出すのはこちら")


def main() -> None:
    p = argparse.ArgumentParser(description="取り置き（TTL の実験用）を作る・見る")
    p.add_argument("command", choices=["add", "list"])
    p.add_argument("--minutes", type=int, default=1, help="何分後に期限が切れるか")
    p.add_argument("--count", type=int, default=1, help="作る数（最大 20）")
    p.add_argument("--table", default=sd.ORDERS_TABLE)
    p.add_argument("--region", default=sd.REGION)
    args = p.parse_args()
    table = boto3.resource("dynamodb", region_name=args.region).Table(args.table)
    if args.command == "add":
        add(table, args.minutes, max(1, min(args.count, 20)))
    else:
        show(table)


if __name__ == "__main__":
    main()
