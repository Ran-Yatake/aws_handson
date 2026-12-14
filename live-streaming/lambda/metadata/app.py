"""応援・投票をまとめて、配信に Timed Metadata として埋め込む（05 章）。

DynamoDB Streams から呼ばれます。CDK で「最大 N 秒ためてから呼ぶ」（maxBatchingWindow）と
「同時に 1 つだけ」（シャードごとの並列度 1）を設定しているので、応援や投票が 1 秒に何十件来ても、
PutMetadata は数秒に 1 回にまとまります（IVS の上限は 1 チャンネルあたり 1 秒に 5 回・1 回 1 KB まで）。

埋め込む JSON（キーは短くして 1 KB に収める）:
{"t": "live", "poll": {"id": ..., "q": ..., "o": [...], "c": [...], "s": "OPEN"},
 "cheers": [{"i": ..., "n": ..., "p": 500, "s": "clap"}], "total": 12345, "ts": 1765...}
"""
import json
import os
import time

import boto3
from botocore.exceptions import ClientError

TABLE_NAME = os.environ["TABLE_NAME"]
CHANNEL_ARN = os.environ["CHANNEL_ARN"]
MAX_BYTES = int(os.environ.get("MAX_METADATA_BYTES", "1000"))  # IVS の上限は 1 KB。少し余裕をみる
MAX_CHEERS = 5

table = boto3.resource("dynamodb").Table(TABLE_NAME)
ivs = boto3.client("ivs")


def _s(image: dict, key: str, default: str = "") -> str:
    value = image.get(key, {})
    return value.get("S", value.get("N", default))


def cheers_from(records: list) -> list:
    """新しく書かれた応援（INSERT）だけを取り出す。新しいものを後ろに並べる。"""
    cheers = []
    for record in records:
        if record.get("eventName") != "INSERT":
            continue
        image = record.get("dynamodb", {}).get("NewImage", {})
        if _s(image, "pk") != "CHEER":
            continue
        cheers.append({
            "i": _s(image, "cheerId"),
            "n": _s(image, "nickname")[:20],
            "p": int(_s(image, "points", "0")),
            "s": _s(image, "stamp", "clap"),
        })
    return cheers[-MAX_CHEERS:]


def has_poll_change(records: list) -> bool:
    return any(
        _s(r.get("dynamodb", {}).get("NewImage", {}), "pk") == "POLL" for r in records
    )


def current_poll() -> dict | None:
    item = table.get_item(Key={"pk": "POLL", "sk": "CURRENT"}, ConsistentRead=True).get("Item")
    if not item:
        return None
    options = [str(o) for o in item.get("options", [])]
    counts = item.get("counts", {})
    return {
        "id": item["pollId"],
        "q": str(item.get("question", ""))[:60],
        "o": [o[:20] for o in options],
        "c": [int(counts.get(o, 0)) for o in options],
        "s": item.get("status", "OPEN"),
    }


def total_points() -> int:
    item = table.get_item(Key={"pk": "TOTAL", "sk": "CHEERS"}).get("Item") or {}
    return int(item.get("points", 0))


def build_payload(poll: dict | None, cheers: list, total: int) -> str:
    """1 KB に収まるまで、古い応援から削る。それでも大きければ質問文を短くする。"""
    payload = {"t": "live", "poll": poll, "cheers": list(cheers), "total": total, "ts": int(time.time())}

    def encoded() -> bytes:
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")

    while len(encoded()) > MAX_BYTES and payload["cheers"]:
        payload["cheers"].pop(0)
    while len(encoded()) > MAX_BYTES and payload["poll"] and len(payload["poll"]["q"]) > 10:
        payload["poll"]["q"] = payload["poll"]["q"][:-10] + "…"
    return encoded().decode("utf-8")


def handler(event, context):
    records = event.get("Records", [])
    cheers = cheers_from(records)
    if not cheers and not has_poll_change(records):
        return {"sent": False, "reason": "nothing to send"}

    poll = current_poll()
    metadata = build_payload(poll, cheers, total_points())
    try:
        ivs.put_metadata(channelArn=CHANNEL_ARN, metadata=metadata)
    except ClientError as e:
        code = e.response["Error"]["Code"]
        if code == "ChannelNotBroadcasting":
            # 配信していないときは埋め込めない。やり直しても同じなので、ログだけ残して終わる
            print(json.dumps({"sent": False, "reason": code, "records": len(records)}))
            return {"sent": False, "reason": code}
        # ThrottlingException など: 例外にすると、Lambda がこのまとまりをもう一度送ってくる（retryAttempts まで）
        print(json.dumps({"sent": False, "reason": code}))
        raise
    print(json.dumps({"sent": True, "records": len(records), "cheers": len(cheers),
                      "bytes": len(metadata.encode("utf-8"))}, ensure_ascii=False))
    return {"sent": True, "bytes": len(metadata.encode("utf-8"))}
