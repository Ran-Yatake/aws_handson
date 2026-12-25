"""注文を 1 件入れる。「在庫を減らす」と「注文を書く」を、トランザクションで同時に行う。

使い方:
  python place_order.py --product P-110 --qty 1
  python place_order.py --product P-110 --qty 1 --order-id 20261225-9001   # 同じ番号で 2 回実行してみる
  python place_order.py --product P-110 --qty 1 --no-transaction --crash   # わざと途中で止める
"""
import argparse
import sys
from datetime import datetime

import boto3
from botocore.exceptions import ClientError

import shopdata as sd

REASONS = {
    "ConditionalCheckFailed": "条件に合わなかった",
    "TransactionConflict": "ほかの書き込みとぶつかった",
    "None": "この操作には問題なし（ほかが失敗したので取り消し）",
}


def main() -> None:
    p = argparse.ArgumentParser(description="在庫を減らして注文を書く")
    p.add_argument("--product", default="P-110")
    p.add_argument("--qty", type=int, default=1)
    p.add_argument("--customer", default="C-001")
    p.add_argument("--order-id", default=None, help="省略すると、いまの日時から作る")
    p.add_argument("--table", default=sd.ORDERS_TABLE)
    p.add_argument("--products-table", default=sd.PRODUCTS_TABLE)
    p.add_argument("--no-transaction", action="store_true", help="2 つの書き込みを別々に行う（悪い例）")
    p.add_argument("--crash", action="store_true", help="--no-transaction のとき、在庫を減らした直後に止まる")
    p.add_argument("--region", default=sd.REGION)
    args = p.parse_args()
    if args.qty < 1:
        p.error("--qty は 1 以上にしてください")

    ddb = boto3.resource("dynamodb", region_name=args.region)
    products, orders = ddb.Table(args.products_table), ddb.Table(args.table)
    product = products.get_item(Key={"productId": args.product}, ConsistentRead=True).get("Item")
    if not product:
        sys.exit(f"商品 {args.product} がありません。先に load_orders.py を実行してください。")
    print(f"注文の前の在庫: {product['name']} {product['stock']} 個")

    order_id = args.order_id or datetime.now().strftime("%Y%m%d-%H%M%S")
    order = {
        "customerId": args.customer, "orderId": order_id, "status": "PENDING",
        "amount": product["price"] * args.qty,
        "items": [{"productId": args.product, "name": product["name"], "qty": args.qty, "price": product["price"]}],
    }
    # ① 在庫が足りるときだけ減らす
    update = {
        "TableName": args.products_table, "Key": {"productId": args.product},
        "UpdateExpression": "SET stock = stock - :q",
        "ConditionExpression": "stock >= :q",
        "ExpressionAttributeValues": {":q": args.qty},
    }
    # ② 同じ注文がまだないときだけ書く
    put = {"TableName": args.table, "Item": order, "ConditionExpression": "attribute_not_exists(orderId)"}

    try:
        if args.no_transaction:
            products.update_item(**{k: v for k, v in update.items() if k != "TableName"})
            print("在庫を減らしました。")
            if args.crash:
                sys.exit("★ ここでプログラムが止まりました（注文は書かれていません）。在庫を見てみましょう。")
            orders.put_item(Item=order, ConditionExpression=put["ConditionExpression"])
        else:
            # resource の下にある client は、Python の値をそのまま渡せる
            res = ddb.meta.client.transact_write_items(
                TransactItems=[{"Update": update}, {"Put": put}], ReturnConsumedCapacity="TOTAL")
            for c in res.get("ConsumedCapacity", []):
                print(f"  消費した書き込みキャパシティー: {c['TableName']} = {c['CapacityUnits']}")
    except ClientError as e:
        code = e.response["Error"]["Code"]
        if code == "TransactionCanceledException":
            print("✕ トランザクションは取り消されました（在庫も注文も変わっていません）")
            for name, r in zip(("① 在庫を減らす", "② 注文を書く"), e.response.get("CancellationReasons", [])):
                print(f"  {name}: {r['Code']} … {REASONS.get(r['Code'], '')}")
        elif code == "ConditionalCheckFailedException":
            print("✕ 条件に合わなかったので、書き込みは行われませんでした")
        else:
            raise
        sys.exit(1)

    after = products.get_item(Key={"productId": args.product}, ConsistentRead=True)["Item"]
    print(f"○ 注文 {order_id} を受け付けました（{order['amount']:,} 円）")
    print(f"注文の後の在庫: {after['stock']} 個")


if __name__ == "__main__":
    main()
