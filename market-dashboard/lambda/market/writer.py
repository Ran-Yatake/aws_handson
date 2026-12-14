"""Flink の出力 (signals ストリーム) を受け取り、画面に配信して、DynamoDB に保存する。

1 回の呼び出しで、最大 100 件のレコードがまとめて届く。
  1. base64 をデコードして、tick（1 ティック）と ma（移動平均）に分ける
  2. AppSync Events に発行する（/market/prices と /market/alerts）… 先に配信して遅延を小さくする
  3. DynamoDB に保存する（銘柄ごとの最新値 + アラートの履歴）
"""

import base64
import json
import os
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import boto3

import events_client

JST = timezone(timedelta(hours=9))
ALERT_TTL_HOURS = 24  # アラートは 24 時間で自動的に消す（DynamoDB の TTL）

dynamodb = boto3.resource("dynamodb")
latest_table = dynamodb.Table(os.environ["LATEST_TABLE"])
alerts_table = dynamodb.Table(os.environ["ALERTS_TABLE"])


def handler(event, context):
    # 1. デコードして分ける
    ticks, mas = [], []
    for record in event.get("Records", []):
        data = json.loads(base64.b64decode(record["kinesis"]["data"]))
        if data.get("kind") == "tick":
            # Flink の出力が signals ストリームに届いた時刻（遅延の計測用）
            data["arrival_ms"] = int(record["kinesis"]["approximateArrivalTimestamp"] * 1000)
            ticks.append(data)
        elif data.get("kind") == "ma":
            mas.append(data)
    alerts = [t for t in ticks if t.get("alert")]
    print(f"受信: tick {len(ticks)} 件 / ma {len(mas)} 件 / アラート {len(alerts)} 件")

    # 2. 配信（リアルタイム表示は「ベストエフォート」。失敗しても保存は続ける）
    publish_ms = int(time.time() * 1000)
    for t in ticks:
        t["publish_ms"] = publish_ms
    try:
        if ticks or mas:
            events_client.publish("/market/prices", [{"ticks": ticks, "mas": mas}])
        if alerts:
            events_client.publish("/market/alerts", alerts)
    except Exception as e:  # noqa: BLE001 学習用：配信のエラーはログに出すだけ
        print(f"AppSync Events への発行に失敗しました: {e}")

    # 3. 保存
    save_latest(ticks, mas)
    save_alerts(alerts)
    return {"ticks": len(ticks), "mas": len(mas), "alerts": len(alerts)}


def num(value):
    """DynamoDB は float を受け付けないので Decimal に変換する。"""
    return Decimal(str(value))


def save_latest(ticks, mas):
    # 同じ銘柄が何件あっても、書き込むのは一番新しい 1 件だけ（書き込み回数 = 料金の節約）
    newest = {}
    for t in ticks:
        if t["symbol"] not in newest or t["event_ms"] >= newest[t["symbol"]]["event_ms"]:
            newest[t["symbol"]] = t
    for t in newest.values():
        latest_table.update_item(
            Key={"symbol": t["symbol"]},
            UpdateExpression="SET #n = :n, price = :p, prevPrice = :pp, changePct = :c, eventMs = :e",
            ExpressionAttributeNames={"#n": "name"},  # name は DynamoDB の予約語なので別名を使う
            ExpressionAttributeValues={
                ":n": t["name"], ":p": num(t["price"]), ":pp": num(t["prev_price"]),
                ":c": num(t["change_pct"]), ":e": t["event_ms"],
            },
        )

    newest_ma = {}
    for m in mas:
        if m["symbol"] not in newest_ma or m["last_event_ms"] >= newest_ma[m["symbol"]]["last_event_ms"]:
            newest_ma[m["symbol"]] = m
    for m in newest_ma.values():
        # tick とは別の項目だけを更新するので、価格は上書きされない
        latest_table.update_item(
            Key={"symbol": m["symbol"]},
            UpdateExpression="SET ma = :ma, maWindowEnd = :w",
            ExpressionAttributeValues={":ma": num(m["ma"]), ":w": m["window_end"]},
        )


def save_alerts(alerts):
    with alerts_table.batch_writer() as batch:
        for a in alerts:
            event_time = datetime.fromtimestamp(a["event_ms"] / 1000, JST)
            batch.put_item(Item={
                "day": event_time.strftime("%Y-%m-%d"),               # パーティションキー：日付（日本時間）
                "sk": f"{a['event_ms']:013d}#{a['symbol']}",          # ソートキー：時刻順に並ぶ
                "symbol": a["symbol"],
                "name": a["name"],
                "alert": a["alert"],
                "price": num(a["price"]),
                "prevPrice": num(a["prev_price"]),
                "changePct": num(a["change_pct"]),
                "eventMs": a["event_ms"],
                "expiresAt": int(time.time()) + ALERT_TTL_HOURS * 3600,  # TTL（秒）
            })
