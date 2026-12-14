"""架空のゲーム「ほしくずアイランド」のプレイログを、リアルタイムに Kinesis Data Streams へ送る。

使い方:
    python game_simulator.py                  # 30 人が遊んでいる状態を再現（Ctrl + C で止める）
    python game_simulator.py --players 60     # 同時接続数を増やす
    python game_simulator.py --hotspot D3     # 竜の谷 (D3) で「イベント発生中」= 倒されやすくする
    python game_simulator.py --minutes 10     # 10 分たったら自動で止める
    python game_simulator.py --dry-run        # AWS に送らず、画面に表示するだけ（動作確認用）

1 秒ごとに、ログイン中のプレイヤーが行動（移動・敵を倒す・倒される・課金…）して、
その結果をイベント（JSON）としてまとめて送る。
"""

import argparse
import json
import time
from collections import Counter

import boto3

from game_world import AREAS, Player, new_rng

PUT_LIMIT = 500  # PutRecords は 1 回 500 件まで


def main():
    parser = argparse.ArgumentParser(description="架空のゲームのプレイログを Kinesis に送ります")
    parser.add_argument("--stream", default="game-log-events", help="Kinesis のストリーム名")
    parser.add_argument("--players", type=int, default=30, help="同時にログインしている人数の目安（既定: 30）")
    parser.add_argument("--rate", type=float, default=0.5, help="1 人が 1 秒に行動する確率（既定: 0.5）")
    parser.add_argument("--hotspot", choices=sorted(AREAS), help="倒されやすくするエリア（例: D3）")
    parser.add_argument("--minutes", type=float, default=0, help="この分数で止める（0 なら Ctrl + C まで）")
    parser.add_argument("--seed", type=int, default=None, help="乱数のシード（同じ値なら同じ動きになる）")
    parser.add_argument("--dry-run", action="store_true", help="送信せずに画面に表示する")
    parser.add_argument("--region", default=None, help="リージョン（省略時は AWS CLI の設定を使う）")
    args = parser.parse_args()

    rng = new_rng(args.seed)
    kinesis = None if args.dry_run else boto3.client("kinesis", region_name=args.region)

    # リアルタイム用のプレイヤーは P9xxxx（過去データ用の P0xxxx と重ならないように）
    pool = [Player(f"P9{i:04d}", rng) for i in range(args.players * 3)]
    for p in pool:
        p.level = rng.randint(1, 15)  # すでに遊び込んでいる人もいる（レベルをばらつかせる）
    started = time.time()
    total = Counter()
    deaths = Counter()
    last_report = started

    print(f"送信先: {'（dry-run）' if args.dry_run else args.stream}  同時接続の目安: {args.players} 人"
          + (f"  イベント発生中: {args.hotspot} {AREAS[args.hotspot][0]}" if args.hotspot else ""))
    print("Ctrl + C で止まります。")
    try:
        while True:
            tick = time.time()
            now_ms = int(tick * 1000)
            events = []

            online = [p for p in pool if p.online]
            # 足りない分をログインさせる（少しずつ）
            offline = [p for p in pool if not p.online]
            for p in rng.sample(offline, k=min(len(offline), max(0, args.players - len(online)), 3)):
                events += p.login(now_ms + rng.randint(0, 999))

            for p in online:
                t = now_ms + rng.randint(0, 999)  # 1 秒の中でばらつかせる
                if rng.random() < 1 / 240:  # 平均 4 分くらいでログアウト
                    events += p.logout(t)
                elif rng.random() < args.rate:
                    events += p.step(t, hotspot=args.hotspot)

            send(kinesis, args.stream, events, args.dry_run)
            for e in events:
                total[e["event_type"]] += 1
                if e["event_type"] == "death":
                    deaths[e["area_id"]] += 1

            if tick - last_report >= 10:
                last_report = tick
                top = "、".join(f"{a} {AREAS[a][0]} {n}" for a, n in deaths.most_common(3)) or "なし"
                print(f"[{time.strftime('%H:%M:%S')}] 送信 {sum(total.values())} 件"
                      f"（ログイン中 {len([p for p in pool if p.online])} 人） 死亡の多いエリア: {top}")

            if args.minutes and tick - started >= args.minutes * 60:
                break
            time.sleep(max(0.0, 1.0 - (time.time() - tick)))
    except KeyboardInterrupt:
        pass

    print("\n止めました。種類ごとの件数:")
    for event_type, n in total.most_common():
        print(f"  {event_type:<9} {n:>7} 件")


def send(kinesis, stream, events, dry_run):
    if not events:
        return
    if dry_run:
        for e in events[:3]:
            print(json.dumps(e, ensure_ascii=False))
        return
    for i in range(0, len(events), PUT_LIMIT):
        chunk = events[i : i + PUT_LIMIT]
        result = kinesis.put_records(
            StreamName=stream,
            Records=[
                # 末尾に改行を付ける → Firehose が S3 にまとめて書いたとき「1 行 = 1 イベント」になる
                {"Data": (json.dumps(e, ensure_ascii=False) + "\n").encode("utf-8"), "PartitionKey": e["player_id"]}
                for e in chunk
            ],
        )
        if result["FailedRecordCount"]:
            print(f"! {result['FailedRecordCount']} 件の送信に失敗しました（スループット超過の可能性）")


if __name__ == "__main__":
    main()
