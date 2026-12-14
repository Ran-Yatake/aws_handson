"""新着フィードの Lambda を「わざと失敗させる」スイッチ（07 章。DLQ の体験）。

    python feed_switch.py pause    # 止める → feed の Lambda が失敗し続け、3 回で DLQ へ
    python feed_switch.py resume   # 直す（下流のシステムが復旧した、のたとえ）
    python feed_switch.py status

DynamoDB の CONFIG / feed の paused を書き換えるだけ。Lambda のコードや設定は変えない。
"""
import argparse

import boto3

import stack_outputs

KEY = {"pk": "CONFIG", "sk": "feed"}


def main() -> None:
    parser = argparse.ArgumentParser(description="新着フィードを止める / 直す")
    parser.add_argument("cmd", choices=["pause", "resume", "status"])
    args = parser.parse_args()
    table = boto3.resource("dynamodb", region_name=stack_outputs.REGION).Table(stack_outputs.get("TableName"))
    if args.cmd == "pause":
        table.put_item(Item={**KEY, "paused": True})
    elif args.cmd == "resume":
        table.put_item(Item={**KEY, "paused": False})
    item = table.get_item(Key=KEY).get("Item") or {}
    print("新着フィード:", "停止中（わざと失敗します）" if item.get("paused") else "動作中")


if __name__ == "__main__":
    main()
