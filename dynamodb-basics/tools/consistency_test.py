"""書いた直後に読んで、古い値が返ることがあるかを数える。

  テーブルを「結果整合性」で読む／「強い整合性」で読む／GSI を読む、の 3 つを比べる。
  テスト用の項目（customerId = C-TEST）を 1 件だけ書き換え、最後に消す。

使い方:
  python consistency_test.py            # 50 回くり返す
  python consistency_test.py --times 100
"""
import argparse

import boto3
from boto3.dynamodb.conditions import Key

import shopdata as sd

KEY = {"customerId": "C-TEST", "orderId": "20260101-9999"}
STATUS = "TEST"


def main() -> None:
    p = argparse.ArgumentParser(description="結果整合性と強い整合性を比べる")
    p.add_argument("--table", default=sd.ORDERS_TABLE)
    p.add_argument("--times", type=int, default=50)
    p.add_argument("--region", default=sd.REGION)
    args = p.parse_args()
    times = max(1, min(args.times, 300))

    table = boto3.resource("dynamodb", region_name=args.region).Table(args.table)
    table.load()
    has_gsi = any(i["IndexName"] == sd.STATUS_INDEX and i.get("IndexStatus") == "ACTIVE"
                  for i in table.global_secondary_indexes or [])
    stale = {"結果整合性": 0, "強い整合性": 0, "GSI": 0}
    try:
        for n in range(1, times + 1):
            table.put_item(Item={**KEY, "status": STATUS, "amount": n})
            # 書き込みの「成功」が返ってきた直後に読む
            if has_gsi:
                items = table.query(IndexName=sd.STATUS_INDEX,
                                    KeyConditionExpression=Key("status").eq(STATUS))["Items"]
                stale["GSI"] += not items or items[0]["amount"] != n
            item = table.get_item(Key=KEY).get("Item", {})
            stale["結果整合性"] += item.get("amount") != n
            item = table.get_item(Key=KEY, ConsistentRead=True).get("Item", {})
            stale["強い整合性"] += item.get("amount") != n
    finally:
        table.delete_item(Key=KEY)

    print(f"{times} 回書いて、直後に読みました。古い値（または「まだない」）が返った回数:")
    print(f"  GetItem（結果整合性）: {stale['結果整合性']} 回")
    print(f"  GetItem（強い整合性）: {stale['強い整合性']} 回")
    print(f"  GSI を Query          : {str(stale['GSI']) + ' 回' if has_gsi else '（GSI がまだありません）'}")


if __name__ == "__main__":
    main()
