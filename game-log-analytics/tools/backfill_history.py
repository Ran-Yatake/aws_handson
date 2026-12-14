"""過去 14 日分のプレイログを作って、S3 のデータレイクに直接置く（リテンション分析用）。

リアルタイムのシミュレーターだけでは「1 日後・7 日後に戻ってきたか」を分析できないので、
過去のプレイログをまとめて作る。Firehose と同じフォルダ構成（raw/dt=YYYY-MM-DD/）で置くので、
Redshift からはリアルタイムのデータと区別なく扱える。

使い方:
    python backfill_history.py --bucket game-log-lake-123456789012
    python backfill_history.py --bucket ... --days 21 --new-players 60
    python backfill_history.py --out-dir ./history   # S3 に送らず、PC のフォルダに書き出す（確認用）
"""

import argparse
import json
import pathlib
from collections import Counter, defaultdict
from datetime import datetime, timedelta

import boto3

from game_world import JST, Player, new_rng


def main():
    parser = argparse.ArgumentParser(description="過去のプレイログを作って S3 に置きます")
    parser.add_argument("--bucket", help="データレイクの S3 バケット名（cdk deploy の出力 LakeBucketName）")
    parser.add_argument("--days", type=int, default=14, help="何日分を作るか（既定: 14 日。昨日までの分）")
    parser.add_argument("--new-players", type=int, default=40, help="1 日に始める新規プレイヤーの数（既定: 40）")
    parser.add_argument("--seed", type=int, default=42, help="乱数のシード（既定: 42。同じ値なら同じデータになる）")
    parser.add_argument("--out-dir", help="S3 ではなく、このフォルダに書き出す")
    parser.add_argument("--region", default=None, help="リージョン（省略時は AWS CLI の設定を使う）")
    args = parser.parse_args()
    if not args.bucket and not args.out_dir:
        parser.error("--bucket か --out-dir のどちらかを指定してください")

    rng = new_rng(args.seed)
    today = datetime.now(JST).replace(hour=0, minute=0, second=0, microsecond=0)
    first_day = today - timedelta(days=args.days)

    players = []
    churned = set()
    by_date = defaultdict(list)
    next_id = 1

    for d in range(args.days):
        day = first_day + timedelta(days=d)
        # 新規プレイヤー（土日は 1.5 倍）
        n_new = int(args.new_players * (1.5 if day.weekday() >= 5 else 1.0))
        for _ in range(n_new):
            player = Player(f"P0{next_id:04d}", rng)
            player.joined_day = d
            players.append(player)
            next_id += 1

        for p in players:
            if p.player_id in churned:
                continue
            # 始めた日は必ず遊ぶ。続けているプレイヤーも、毎日遊ぶとは限らない
            if p.joined_day != d and rng.random() > 0.7:
                continue
            for _ in range(rng.choice([1, 1, 2])):
                for e in play_session(p, day, rng):
                    by_date[event_date(e)].append(e)
                if rng.random() < p.churn_chance():
                    churned.add(p.player_id)
                    break

    write_all(by_date, args)
    print(f"プレイヤー: {len(players)} 人（うち離脱: {len(churned)} 人）")


def play_session(player, day, rng):
    """1 回のセッション（ログイン〜ログアウト）のイベントを作る。時刻は日本時間の 7 時〜22 時台。"""
    start = day + timedelta(hours=rng.randint(7, 22), minutes=rng.randint(0, 59), seconds=rng.randint(0, 59))
    ts = int(start.timestamp() * 1000)
    events = player.login(ts)
    for _ in range(rng.randint(15, 40)):
        ts += rng.randint(5, 25) * 1000
        events += player.step(ts)
    ts += rng.randint(5, 25) * 1000
    events += player.logout(ts)
    return events


def event_date(event):
    return datetime.fromtimestamp(event["ts"] / 1000, tz=JST).strftime("%Y-%m-%d")


def write_all(by_date, args):
    s3 = None if args.out_dir else boto3.client("s3", region_name=args.region)
    total = Counter()
    for dt in sorted(by_date):
        events = sorted(by_date[dt], key=lambda e: e["ts"])
        body = "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in events).encode("utf-8")
        key = f"raw/dt={dt}/backfill-{dt}.json"
        if s3:
            s3.put_object(Bucket=args.bucket, Key=key, Body=body, ContentType="application/json")
            where = f"s3://{args.bucket}/{key}"
        else:
            path = pathlib.Path(args.out_dir) / key
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(body)
            where = str(path)
        total.update(e["event_type"] for e in events)
        print(f"{dt}: {len(events):>6} 件 → {where}")
    print("種類ごとの件数: " + "、".join(f"{k} {v}" for k, v in total.most_common()))


if __name__ == "__main__":
    main()
