"""配信者として投票を始める・締め切る（05 章）。

    python poll.py start "次に見たいのは？" ねこ いぬ うさぎ   # 選択肢は 2〜4 個
    python poll.py status                                        # いまの数を見る
    python poll.py close                                         # 締め切る（結果が画面に出る）
    python poll.py clear                                         # 投票を画面から消す

投票は DynamoDB の POLL / CURRENT という 1 つの項目です。書き換えると DynamoDB Streams 経由で
metadata の Lambda が動き、配信に Timed Metadata として埋め込まれます（PutMetadata を呼ぶのは Lambda だけ）。
"""
import argparse
import secrets
import time

import boto3

from stack_outputs import REGION, get

table = boto3.resource("dynamodb", region_name=REGION).Table(get("TableName"))
KEY = {"pk": "POLL", "sk": "CURRENT"}


def start(question: str, options: list[str]) -> None:
    if not 2 <= len(options) <= 4:
        raise SystemExit("選択肢は 2〜4 個にしてください")
    if len(set(options)) != len(options):
        raise SystemExit("同じ選択肢が 2 つあります")
    poll_id = f"p{int(time.time())}{secrets.token_hex(2)}"
    table.put_item(Item={
        **KEY,
        "pollId": poll_id,
        "question": question[:60],
        "options": [o[:20] for o in options],
        "counts": {o[:20]: 0 for o in options},  # 投票の API は「ある選択肢の数を 1 増やす」だけ
        "status": "OPEN",
        "startedAt": int(time.time()),
    })
    print(f"投票を始めました: {poll_id} {question} {options}")
    print("数秒後（metadataBatchSeconds + 配信の遅延）に、視聴ページに投票が出ます。")


def status() -> None:
    item = table.get_item(Key=KEY, ConsistentRead=True).get("Item")
    if not item:
        print("投票はありません。")
        return
    total = sum(int(v) for v in item["counts"].values())
    print(f"{item['pollId']}（{item['status']}）{item['question']}  合計 {total} 票")
    for option in item["options"]:
        n = int(item["counts"].get(option, 0))
        bar = "■" * n if n <= 40 else "■" * 40 + "…"
        print(f"  {option:10} {n:4d} {bar}")


def close() -> None:
    table.update_item(Key=KEY, UpdateExpression="SET #s = :closed", ConditionExpression="attribute_exists(pk)",
                      ExpressionAttributeNames={"#s": "status"}, ExpressionAttributeValues={":closed": "CLOSED"})
    print("締め切りました。")
    status()


def clear() -> None:
    # 項目を消すと NewImage がないので Lambda は動かない。「HIDDEN」にして、画面から消すことを伝える
    table.update_item(Key=KEY, UpdateExpression="SET #s = :h", ConditionExpression="attribute_exists(pk)",
                      ExpressionAttributeNames={"#s": "status"}, ExpressionAttributeValues={":h": "HIDDEN"})
    print("投票を画面から消しました。")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="投票を操作する")
    sub = parser.add_subparsers(dest="command", required=True)
    p_start = sub.add_parser("start", help="投票を始める")
    p_start.add_argument("question")
    p_start.add_argument("options", nargs="+")
    sub.add_parser("status", help="いまの数を見る")
    sub.add_parser("close", help="締め切る")
    sub.add_parser("clear", help="画面から消す")
    args = parser.parse_args()
    if args.command == "start":
        start(args.question, args.options)
    elif args.command == "status":
        status()
    elif args.command == "close":
        close()
    else:
        clear()
