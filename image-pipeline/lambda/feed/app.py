"""新着フィードを作る Lambda（SQS から呼ばれる）。

SNS の「公開した（PUBLISHED）」メッセージが、SQS を通って届く（raw メッセージ配信なので、本文はそのままの JSON）。
新着フィードの項目（pk=FEED, sk=<公開日時>#<画像 ID>）を DynamoDB に書く。

- 一部のメッセージだけ失敗したときは batchItemFailures で「失敗したものだけ」をキューに戻す
- 3 回失敗したメッセージは、SQS が DLQ（image-pipeline-feed-dlq）に移す
- 学習用: CONFIG / feed の paused が true のあいだは、わざと失敗する（07 章。tools/feed_switch.py で切り替え）
"""
import json
import os
import time

import boto3

TABLE_NAME = os.environ["TABLE_NAME"]
FEED_TTL_DAYS = int(os.environ.get("FEED_TTL_DAYS", "7"))

table = boto3.resource("dynamodb").Table(TABLE_NAME)


class FeedPaused(Exception):
    """フィードの更新が止められている（下流のシステムが止まっている、のたとえ）。"""


def is_paused() -> bool:
    item = table.get_item(Key={"pk": "CONFIG", "sk": "feed"}).get("Item") or {}
    return bool(item.get("paused"))


def to_feed_item(message: dict) -> dict:
    if message.get("type") != "PUBLISHED":
        raise ValueError(f"unexpected type: {message.get('type')}")
    published_at = message["publishedAt"]
    image_id = message["imageId"]
    return {
        "pk": "FEED",
        # 同じメッセージが 2 回届いても、同じキーに上書きされるだけ（冪等）
        "sk": f"{published_at}#{image_id}",
        "imageId": image_id,
        "title": message.get("title", ""),
        "owner": message.get("owner", ""),
        "thumbKey": message.get("thumbKey"),
        "labels": message.get("labels") or [],
        "publishedAt": published_at,
        "expiresAt": int(time.time()) + FEED_TTL_DAYS * 24 * 3600,
    }


def handler(event, context):
    paused = is_paused()
    failures = []
    for record in event.get("Records", []):
        message_id = record["messageId"]
        receive_count = record.get("attributes", {}).get("ApproximateReceiveCount", "?")
        try:
            if paused:
                raise FeedPaused("feed is paused (CONFIG/feed.paused = true)")
            message = json.loads(record["body"])
            table.put_item(Item=to_feed_item(message))
            print(f"OK   {message_id} imageId={message.get('imageId')} receiveCount={receive_count}")
        except Exception as e:  # 1 件の失敗で、ほかのメッセージまでやり直しにならないようにする
            print(f"FAIL {message_id} receiveCount={receive_count} {type(e).__name__}: {e}")
            failures.append({"itemIdentifier": message_id})
    # ここに入れたメッセージだけが、可視性タイムアウトのあとで再び届く
    return {"batchItemFailures": failures}
