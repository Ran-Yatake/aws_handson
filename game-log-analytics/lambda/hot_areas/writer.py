"""Flink の集計結果（Kinesis ストリーム game-log-hot-areas）を DynamoDB に保存する。

Flink から届くレコードの例（1 件 = 1 つのウィンドウの 1 エリア分）:
  {"window_type": "HOP", "window_start": "2026-12-08 10:00:10", "window_end": "2026-12-08 10:01:10",
   "area_id": "D3", "deaths": 12, "players": 7}

DynamoDB のキー:
  パーティションキー window_type = "TUMBLE" または "HOP"
  ソートキー       window_key  = "<window_end>#<area_id>"（時刻順に並ぶので「最新のウィンドウ」を取り出しやすい）
"""

import base64
import json
import os
import time

import boto3

TABLE_NAME = os.environ["TABLE_NAME"]
TTL_HOURS = int(os.environ.get("TTL_HOURS", "6"))

table = boto3.resource("dynamodb").Table(TABLE_NAME)


def handler(event, context):
    expires_at = int(time.time()) + TTL_HOURS * 3600
    items = {}
    for record in event.get("Records", []):
        try:
            row = json.loads(base64.b64decode(record["kinesis"]["data"]))
            item = to_item(row, expires_at)
        except (ValueError, KeyError) as e:
            print(f"! 読み取れないレコードをスキップ: {e}")
            continue
        # 同じキーが同じバッチに 2 回来たら、後のほうで上書きする
        items[(item["window_type"], item["window_key"])] = item

    # batch_writer は 25 件ずつまとめて書き込み、失敗した分は自動で再送してくれる
    with table.batch_writer() as batch:
        for item in items.values():
            batch.put_item(Item=item)

    print(f"受信: {len(event.get('Records', []))} 件 / 保存: {len(items)} 件")
    return {"saved": len(items)}


def to_item(row, expires_at):
    window_type = str(row["window_type"]).upper()
    if window_type not in ("TUMBLE", "HOP"):
        raise ValueError(f"window_type が不正です: {window_type}")
    return {
        "window_type": window_type,
        "window_key": f"{row['window_end']}#{row['area_id']}",
        "window_start": row["window_start"],
        "window_end": row["window_end"],
        "area_id": row["area_id"],
        "deaths": int(row["deaths"]),
        "players": int(row.get("players") or 0),
        "expires_at": expires_at,
    }
