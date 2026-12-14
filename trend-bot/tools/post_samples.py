"""架空の SNS 投稿（samples/posts_ja.json）を Kinesis Data Streams に直接送る。

実際の SNS の API は有料だったり利用規約が厳しかったりするため、学習用に
架空のゲーム「スターフォージ」の発売前後の投稿を用意している。

使い方:
    python post_samples.py               # 全件を一度に送る（投稿時刻は直近 12 時間に散らばる）
    python post_samples.py --interval 3  # 3 秒ごとに 1 件ずつ送る（リアルタイムの雰囲気）
    python post_samples.py --hours 24    # 投稿時刻を直近 24 時間に散らばらせる

同じ投稿を何度送っても、id が同じなので OpenSearch では 1 件として扱われる（冪等）。
"""

import argparse
import json
import pathlib
import time
from datetime import datetime, timedelta, timezone

import boto3

BASE_DIR = pathlib.Path(__file__).resolve().parent.parent
SOURCE_NAME = "sample-sns"


def main():
    parser = argparse.ArgumentParser(description="架空の SNS 投稿を Kinesis に送ります")
    parser.add_argument("--stream", default="trend-bot-stream", help="Kinesis のストリーム名")
    parser.add_argument("--hours", type=float, default=12, help="投稿時刻を散らばらせる時間幅（既定: 12 時間）")
    parser.add_argument("--interval", type=float, default=0, help="1 件ずつ送る間隔（秒）。0 なら一度に送る")
    parser.add_argument("--region", default=None, help="リージョン（省略時は AWS CLI の設定を使う）")
    args = parser.parse_args()

    samples = json.loads((BASE_DIR / "samples" / "posts_ja.json").read_text(encoding="utf-8"))
    kinesis = boto3.client("kinesis", region_name=args.region)
    now = datetime.now(timezone.utc)

    posts = []
    for i, sample in enumerate(samples):
        if args.interval > 0:
            posted_at = now  # 1 件ずつ送る場合は「今」投稿されたことにする
        else:
            # 古い投稿から新しい投稿へ、時間幅の中に均等に並べる
            posted_at = now - timedelta(hours=args.hours) * (1 - i / max(len(samples) - 1, 1))
        posts.append(
            {
                "id": f"sns-{i + 1:03d}",
                "source": SOURCE_NAME,
                "lang": "ja",
                "text": sample["text"],
                "url": f"https://sns.example.com/{sample['user']}/{i + 1}",
                "publishedAt": posted_at.isoformat(),
                "collectedAt": posted_at.isoformat(),
            }
        )

    if args.interval > 0:
        for post in posts:
            put(kinesis, args.stream, [post])
            print(f"送信: {post['text']}")
            time.sleep(args.interval)
    else:
        put(kinesis, args.stream, posts)
        print(f"{len(posts)} 件を {args.stream} に送りました")


def put(kinesis, stream, posts):
    result = kinesis.put_records(
        StreamName=stream,
        Records=[
            {"Data": json.dumps(p, ensure_ascii=False).encode("utf-8"), "PartitionKey": SOURCE_NAME} for p in posts
        ],
    )
    if result["FailedRecordCount"]:
        print(f"! {result['FailedRecordCount']} 件の送信に失敗しました")


if __name__ == "__main__":
    main()
