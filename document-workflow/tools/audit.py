"""1 件の申請の「監査ログ」（だれが・いつ・何をしたか）を時刻の順に表示する（07 章）。DynamoDB を直接読む。

    python audit.py <claimId>
    python audit.py <claimId> --full     # detail（JSON）を省略せずに表示する
"""
import argparse
import json

import boto3
from boto3.dynamodb.conditions import Key

import stack_outputs


def main():
    parser = argparse.ArgumentParser(description="監査ログを見る")
    parser.add_argument("claim_id")
    parser.add_argument("--full", action="store_true")
    args = parser.parse_args()
    table = boto3.resource("dynamodb", region_name=stack_outputs.REGION).Table(stack_outputs.get("TableName"))
    res = table.query(KeyConditionExpression=Key("pk").eq(f"CLAIM#{args.claim_id}") & Key("sk").begins_with("AUDIT#"))
    items = res.get("Items", [])
    if not items:
        raise SystemExit("監査ログがありません（申請 ID を確認してください）。")
    print(f"申請 {args.claim_id} の監査ログ（{len(items)} 件）")
    for a in items:  # sk が「AUDIT#時刻#…」なので、時刻の順に並ぶ
        detail = a.get("detail", "")
        if args.full:
            try:
                detail = json.dumps(json.loads(detail), ensure_ascii=False, indent=2)
            except json.JSONDecodeError:
                pass
        else:
            detail = detail[:90]
        print(f"{a['at'][:23]}  {a['actor']:14} {a['action']:20} {detail}")


if __name__ == "__main__":
    main()
