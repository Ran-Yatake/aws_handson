"""架空の注文と商品を DynamoDB に入れる。

使い方:
  python load_orders.py --dry-run          # AWS にはつながず、データの中身と大きさだけ見る
  python load_orders.py                    # 注文 3,000 件と商品 10 件を入れる
  python load_orders.py --table dynamodb-basics-orders --products-table dynamodb-basics-products

何度実行しても、同じキーの項目を上書きするだけ（件数は増えない）。在庫も最初の数に戻る。
"""
import argparse
import json
from collections import Counter

import boto3

import shopdata as sd

MAX_COUNT = 5000  # 入れすぎ防止


def batch_put(client_resource, table_name: str, items: list[dict]) -> float:
    """BatchWriteItem（25 件ずつ）で入れる。消費した書き込みキャパシティーを返す。"""
    consumed = 0.0
    for i in range(0, len(items), 25):
        request = {table_name: [{"PutRequest": {"Item": it}} for it in items[i:i + 25]]}
        while request:  # 入りきらなかった分（UnprocessedItems）は、もう一度送る
            res = client_resource.batch_write_item(RequestItems=request, ReturnConsumedCapacity="TOTAL")
            consumed += sum(c["CapacityUnits"] for c in res.get("ConsumedCapacity", []))
            request = res.get("UnprocessedItems") or {}
        if (i // 25) % 20 == 19:
            print(f"  {i + 25:,} 件まで入れました")
    return consumed


def main() -> None:
    p = argparse.ArgumentParser(description="架空の注文と商品を DynamoDB に入れる")
    p.add_argument("--table", default=sd.ORDERS_TABLE)
    p.add_argument("--products-table", default=sd.PRODUCTS_TABLE)
    p.add_argument("--count", type=int, default=3000, help=f"注文の数（最大 {MAX_COUNT}）")
    p.add_argument("--dry-run", action="store_true", help="AWS につながず、データだけ確認する")
    p.add_argument("--region", default=sd.REGION)
    args = p.parse_args()
    if not 1 <= args.count <= MAX_COUNT:
        p.error(f"--count は 1〜{MAX_COUNT} にしてください")

    orders, products = sd.make_orders(args.count), sd.make_products()
    sizes = [sd.item_size(o) for o in orders]
    print(f"注文 {len(orders):,} 件・商品 {len(products)} 件")
    print(f"  注文 1 件の大きさ: 平均 {sum(sizes) / len(sizes):.0f} バイト（{min(sizes)}〜{max(sizes)}）"
          f"、合計 {sum(sizes) / 1024:,.0f} KB")
    print("  状態:", dict(Counter(o["status"] for o in orders)))
    print("  C-001 さんの注文:", sum(o["customerId"] == "C-001" for o in orders), "件\n")
    if args.dry_run:
        print("最初の 1 件:")
        print(json.dumps(orders[0], ensure_ascii=False, indent=2))
        return

    ddb = boto3.resource("dynamodb", region_name=args.region)
    print(f"{args.products_table} に入れています…")
    batch_put(ddb, args.products_table, products)
    print(f"{args.table} に入れています…")
    wcu = batch_put(ddb, args.table, orders)
    print(f"\n終わりました。注文の書き込みで使ったキャパシティー: {wcu:,.0f}（1 件あたり {wcu / len(orders):.1f}）")


if __name__ == "__main__":
    main()
