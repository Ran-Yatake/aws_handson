"""みかづき書店の本のデータを、DynamoDB の表に入れたり、見たりする道具。

表の名前は CDK が自動で付けるので、スタックの出力（BooksTableName）から調べます。

使い方:
  python tools/books.py put  --stack MikazukiBooks          # 本を 6 冊入れる
  python tools/books.py put  --stack MikazukiBooks --count 3
  python tools/books.py list --stack MikazukiBooks          # 入っている本を見る
"""
import argparse
import sys

import boto3
from botocore.exceptions import ClientError

# 題名・著者は、すべて架空です
BOOKS = [
    {"bookId": "moon-cafe", "title": "月の裏側の喫茶店", "author": "青野みなと", "genre": "小説",
     "price": 1650, "comment": "寝る前に 1 章ずつ読みたい、静かなお話です。", "cover": "moon-cafe.svg"},
    {"bookId": "star-map", "title": "はじめての星図", "author": "三宅ほたる", "genre": "科学",
     "price": 1980, "comment": "ベランダからでも楽しめます。", "cover": "star-map.svg"},
    {"bookId": "rainy-math", "title": "雨の日の数学", "author": "北原つむぎ", "genre": "科学",
     "price": 1760, "comment": "数式が苦手な人にこそ、おすすめです。", "cover": "rainy-math.svg"},
    {"bookId": "cat-street", "title": "猫と歩く商店街", "author": "小田まひろ", "genre": "エッセイ",
     "price": 1430, "comment": "どの章から読んでも大丈夫です。", "cover": "cat-street.svg"},
    {"bookId": "night-kitchen", "title": "夜ふかしの台所", "author": "森下いおり", "genre": "料理",
     "price": 1540, "comment": "読むとおなかがすきます。", "cover": "night-kitchen.svg"},
    {"bookId": "small-sea", "title": "小さな海の図鑑", "author": "浜崎なぎさ", "genre": "図鑑",
     "price": 2420, "comment": "磯遊びに持って行けます。", "cover": "small-sea.svg"},
]


def find_table_name(session, stack_name):
    """スタックの出力から、表の名前を取り出す。"""
    cfn = session.client("cloudformation")
    try:
        stack = cfn.describe_stacks(StackName=stack_name)["Stacks"][0]
    except ClientError as error:
        sys.exit(f"スタック {stack_name} を読めませんでした: {error.response['Error']['Message']}")
    for output in stack.get("Outputs", []):
        if output["OutputKey"] == "BooksTableName":
            return output["OutputValue"]
    sys.exit(f"スタック {stack_name} に、出力 BooksTableName がありません。スタックの名前を確かめてください。")


def put_books(table, count):
    with table.batch_writer() as batch:
        for book in BOOKS[:count]:
            batch.put_item(Item=book)
    print(f"{min(count, len(BOOKS))} 冊入れました")


def list_books(table):
    items = sorted(table.scan()["Items"], key=lambda item: item["bookId"])
    for item in items:
        print(f"  {item['bookId']:<14} {item['title']}（{item['author']}）{item['price']} 円")
    print(f"合計 {len(items)} 冊")


def main():
    parser = argparse.ArgumentParser(description="本のデータを入れる・見る")
    parser.add_argument("action", choices=["put", "list"])
    parser.add_argument("--stack", required=True, help="スタックの名前（例: MikazukiBooks）")
    parser.add_argument("--count", type=int, default=len(BOOKS), help="入れる冊数（1〜6）")
    parser.add_argument("--region", default="ap-northeast-1")
    args = parser.parse_args()

    session = boto3.Session(region_name=args.region)
    name = find_table_name(session, args.stack)
    print(f"表: {name}")
    table = session.resource("dynamodb").Table(name)
    if args.action == "put":
        put_books(table, max(1, args.count))
    else:
        list_books(table)


if __name__ == "__main__":
    main()
