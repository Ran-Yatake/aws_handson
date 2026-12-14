"""Flink の集計結果（DynamoDB の game-log-hot-areas）を、ターミナルにマップの形で表示する。

使い方:
    python watch_hot_areas.py                 # スライディング（HOP）の結果を 10 秒ごとに表示
    python watch_hot_areas.py --window tumble # タンブリング（TUMBLE）の結果を表示
    python watch_hot_areas.py --once          # 1 回だけ表示して終わる
"""

import argparse
import time

import boto3
from boto3.dynamodb.conditions import Key

from game_world import AREAS

BAR = "■"


def main():
    parser = argparse.ArgumentParser(description="死亡多発エリアをマップで表示します")
    parser.add_argument("--table", default="game-log-hot-areas", help="DynamoDB のテーブル名")
    parser.add_argument("--window", choices=["hop", "tumble"], default="hop", help="ウィンドウの種類（既定: hop）")
    parser.add_argument("--interval", type=float, default=10, help="更新の間隔（秒）")
    parser.add_argument("--once", action="store_true", help="1 回だけ表示する")
    parser.add_argument("--region", default=None, help="リージョン（省略時は AWS CLI の設定を使う）")
    args = parser.parse_args()

    table = boto3.resource("dynamodb", region_name=args.region).Table(args.table)
    try:
        while True:
            show(latest_window(table, args.window.upper()), args.window.upper())
            if args.once:
                break
            time.sleep(args.interval)
    except KeyboardInterrupt:
        pass


def latest_window(table, window_type):
    """最新のウィンドウ（window_end が一番新しいもの）の行だけを返す。"""
    resp = table.query(
        KeyConditionExpression=Key("window_type").eq(window_type),
        ScanIndexForward=False,  # ソートキーの降順 = 新しい順
        Limit=50,
    )
    items = resp.get("Items", [])
    if not items:
        return []
    newest = items[0]["window_end"]
    return [i for i in items if i["window_end"] == newest]


def show(rows, window_type):
    print()
    if not rows:
        print(f"[{time.strftime('%H:%M:%S')}] {window_type} の集計結果がまだありません（Flink アプリは実行中ですか？）")
        return
    deaths = {r["area_id"]: int(r["deaths"]) for r in rows}
    top = max(deaths.values())
    label = "スライディング（10 秒ごと）" if window_type == "HOP" else "タンブリング（1 分ごと）"
    print(f"[{time.strftime('%H:%M:%S')}] 死亡数 {label}  {rows[0]['window_start']} 〜 {rows[0]['window_end']}")
    print("       1          2          3          4")
    for row in "ABCD":
        cells = []
        for col in "1234":
            n = deaths.get(row + col, 0)
            bar = BAR * round(n / top * 5) if top else ""
            cells.append(f"{n:>3} {bar:<5}")
        print(f"  {row}  " + "  ".join(cells))
    ranking = sorted(deaths.items(), key=lambda kv: kv[1], reverse=True)[:3]
    print("  ワースト 3: " + "、".join(f"{a} {AREAS[a][0]}（{n} 回）" for a, n in ranking))


if __name__ == "__main__":
    main()
