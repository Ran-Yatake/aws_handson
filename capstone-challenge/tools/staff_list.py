"""スタッフ用の予約の一覧（案 A の模範解答用・読むだけ）

公開の API には、一覧を付けません。この一覧は、AWS の認証情報（IAM の権限）を持つスタッフだけが、
テーブルのインデックス byEvent を直接読んで表示します。

使い方:
  python staff_list.py --event EV-SPRING
"""
import argparse

import boto3
from boto3.dynamodb.conditions import Key


def main() -> None:
    p = argparse.ArgumentParser(description="予約の一覧を表示する（読むだけ・IAM の権限が必要）")
    p.add_argument("--event", required=True, help="公演の ID（例: EV-SPRING）")
    p.add_argument("--table", default="capstone-challenge")
    p.add_argument("--region", default="ap-northeast-1")
    a = p.parse_args()
    table = boto3.resource("dynamodb", region_name=a.region).Table(a.table)
    rows, kwargs = [], {}
    while True:
        page = table.query(IndexName="byEvent", KeyConditionExpression=Key("eventId").eq(a.event), **kwargs)
        rows += page["Items"]
        if "LastEvaluatedKey" not in page:
            break
        kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]
    for r in rows:
        slip = "用意済み" if r["slipStatus"] == "ready" else "★ まだ"
        print(f"{r['createdAt']}  {', '.join(r['seatIds']):<20} {r['name']} 様  受付票: {slip}")
    print(f"\n{len(rows)} 件の予約があります。画面を開いたままにしないでください（お名前が出ています）。")


if __name__ == "__main__":
    main()
