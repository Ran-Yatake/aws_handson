"""同じ答えを、いろいろな読み方で取り出して、消費キャパシティーを比べる（読むだけ）。

使い方:
  python compare_query_scan.py                     # C-001 さんの注文と、未発送の注文
  python compare_query_scan.py --customer C-010
  python compare_query_scan.py --table dynamodb-basics-orders
"""
import argparse
import time

import boto3
from boto3.dynamodb.conditions import Attr, Key

import shopdata as sd


def read_all(func, **kwargs) -> dict:
    """続き（LastEvaluatedKey）がなくなるまで読み、件数と消費キャパシティーを合計する。"""
    total = {"count": 0, "scanned": 0, "pages": 0, "rcu": 0.0}
    t0 = time.perf_counter()
    while True:
        res = func(ReturnConsumedCapacity="TOTAL", **kwargs)
        total["count"] += res["Count"]  # 返ってきた件数
        total["scanned"] += res["ScannedCount"]  # DynamoDB が読んだ件数（課金はこちら）
        total["pages"] += 1
        total["rcu"] += res.get("ConsumedCapacity", {}).get("CapacityUnits", 0)
        if "LastEvaluatedKey" not in res:
            break
        kwargs["ExclusiveStartKey"] = res["LastEvaluatedKey"]
    total["ms"] = (time.perf_counter() - t0) * 1000
    return total


def show(label: str, r: dict) -> None:
    print(f"  {label}")
    print(f"      返った {r['count']:>5,} 件 / 読んだ {r['scanned']:>5,} 件 / "
          f"{r['pages']} ページ / 消費 {r['rcu']:>6.1f} / {r['ms']:>5.0f} ミリ秒")


def main() -> None:
    p = argparse.ArgumentParser(description="Query と Scan の消費キャパシティーを比べる（読むだけ）")
    p.add_argument("--table", default=sd.ORDERS_TABLE)
    p.add_argument("--customer", default="C-001")
    p.add_argument("--region", default=sd.REGION)
    args = p.parse_args()

    table = boto3.resource("dynamodb", region_name=args.region).Table(args.table)
    table.load()
    gsis = {i["IndexName"] for i in table.global_secondary_indexes or [] if i.get("IndexStatus") == "ACTIVE"}
    lsis = {i["IndexName"] for i in table.local_secondary_indexes or []}
    cust = args.customer

    print(f"■ 問い 1：{cust} さんの注文を全部ください")
    q = read_all(table.query, KeyConditionExpression=Key("customerId").eq(cust))
    s = read_all(table.scan, FilterExpression=Attr("customerId").eq(cust))
    c = read_all(table.query, KeyConditionExpression=Key("customerId").eq(cust), ConsistentRead=True)
    show("A) Query（結果整合性）", q)
    show("B) Query（強い整合性）", c)
    show("C) Scan + フィルター", s)
    if q["rcu"]:
        print(f"      → Scan は Query の {s['rcu'] / q['rcu']:.0f} 倍のキャパシティーを使いました")

    print("\n■ 問い 2：未発送（PENDING）の注文を全部ください")
    show("D) Scan + フィルター", read_all(table.scan, FilterExpression=Attr("status").eq("PENDING")))
    if sd.STATUS_INDEX in gsis:
        show(f"E) GSI（{sd.STATUS_INDEX}）を Query", read_all(
            table.query, IndexName=sd.STATUS_INDEX, KeyConditionExpression=Key("status").eq("PENDING")))
    else:
        print(f"  E) GSI {sd.STATUS_INDEX} は、まだありません（04 章で作ります）")

    print(f"\n■ 問い 3：{cust} さんの、10,000 円以上の注文をください")
    show("F) Query + フィルター", read_all(
        table.query, KeyConditionExpression=Key("customerId").eq(cust), FilterExpression=Attr("amount").gte(10000)))
    if sd.AMOUNT_INDEX in lsis:
        show(f"G) LSI（{sd.AMOUNT_INDEX}）を Query", read_all(
            table.query, IndexName=sd.AMOUNT_INDEX,
            KeyConditionExpression=Key("customerId").eq(cust) & Key("amount").gte(10000)))
    else:
        print(f"  G) LSI {sd.AMOUNT_INDEX} がありません（LSI はテーブルを作るときにしか作れません）")


if __name__ == "__main__":
    main()
