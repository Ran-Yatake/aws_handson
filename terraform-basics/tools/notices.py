"""お知らせのデータ（架空）を、DynamoDB の表に入れる・見る。

使い方:
  python tools/notices.py put                 練習用（hinata-practice-notices）に 4 件入れる
  python tools/notices.py list
  python tools/notices.py put --env prod      本番用の表に入れる
  python tools/notices.py list --env cdk      CDK で作った表を見る
"""
import argparse
import sys

import boto3
from botocore.exceptions import BotoCoreError, ClientError

NOTICES = [
    {"noticeId": "n001", "publishedOn": "2027-01-05", "category": "催し", "flyer": "tea-party.svg",
     "title": "冬のお茶会", "body": "1 階ロビーで、あたたかいお茶を飲みながらお話ししませんか。"},
    {"noticeId": "n002", "publishedOn": "2027-01-08", "category": "講座", "flyer": "star-class.svg",
     "title": "星空の見かた教室", "body": "屋上で、冬の星座をさがします。あたたかい服装でお越しください。"},
    {"noticeId": "n003", "publishedOn": "2027-01-12", "category": "図書室", "flyer": "book-swap.svg",
     "title": "本の交換会", "body": "読み終わった本を 1 冊持ってきて、別の 1 冊と交換しましょう。"},
    {"noticeId": "n004", "publishedOn": "2027-01-15", "category": "お願い", "flyer": "",
     "title": "体育館の床の点検", "body": "1 月 20 日の午前中は、体育館を使えません。"},
]


def main():
    parser = argparse.ArgumentParser(description="お知らせのデータを入れる・見る")
    parser.add_argument("action", choices=["put", "list"])
    parser.add_argument("--env", default="practice", choices=["practice", "dev", "prod", "cdk"])
    parser.add_argument("--region", default="ap-northeast-1")
    args = parser.parse_args()
    name = f"hinata-{args.env}-notices"

    try:
        table = boto3.Session(region_name=args.region).resource("dynamodb").Table(name)
        if args.action == "put":
            for notice in NOTICES:
                table.put_item(Item=notice)
            print(f"{name} に {len(NOTICES)} 件入れました")
            return
        items = sorted(table.scan()["Items"], key=lambda item: item["noticeId"])
        for item in items:
            print(f"{item['noticeId']}  {item['publishedOn']}  {item['title']}")
        print(f"{name}：合計 {len(items)} 件")
    except ClientError as error:
        if error.response["Error"]["Code"] == "ResourceNotFoundException":
            sys.exit(f"{name} が見つかりません。先に terraform apply をしたか、--env が正しいかを確かめてください。")
        sys.exit(f"AWS がエラーを返しました: {error}")
    except BotoCoreError as error:
        sys.exit(f"AWS につなげませんでした。サインインの期限（aws login など）を確かめてください: {error}")


if __name__ == "__main__":
    main()
