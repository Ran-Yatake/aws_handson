"""疑似マーケットのティック（株価の更新）を作って、Kinesis Data Streams に送り続ける。

- 銘柄・会社名はすべて架空のもの（実在の企業・銘柄とは関係ありません）。
- 価格は「ランダムウォーク」で少しずつ動き、ときどき「急騰・急落」が起きる。
- 実行中に銘柄の記号を入力して Enter を押すと、その銘柄を急騰させられる（末尾に - を付けると急落）。

使い方（tools フォルダで、仮想環境を有効にしてから）:
    python ticker.py                 # 0.5 秒ごとに全銘柄のティックを送る（60 分で自動停止）
    python ticker.py --interval 1    # 1 秒ごとにする
    python ticker.py --dry-run       # Kinesis に送らず、画面に表示するだけ
"""

import argparse
import json
import math
import queue
import random
import threading
import time

# 架空の銘柄（記号, 会社名, 初期価格, 1 ティックあたりの値動きの大きさ）
SYMBOLS = [
    ("MOCHI", "もちもち製菓", 1200.0, 0.0015),
    ("NEKO", "ねこのて運輸", 860.0, 0.0020),
    ("SORA", "そらまめ航空", 2400.0, 0.0012),
    ("TANU", "たぬき電力", 540.0, 0.0010),
    ("HOSHI", "ほしぞら通信", 3150.0, 0.0018),
    ("KAME", "かめのこ建設", 1780.0, 0.0008),
]


class Market:
    """全銘柄の現在の価格を持ち、1 ステップずつ動かす。"""

    def __init__(self, spike_rate):
        self.prices = {s: p for s, _, p, _ in SYMBOLS}
        self.spike_rate = spike_rate
        self.forced = queue.Queue()  # キーボードから指示された急変

    def step(self):
        forced = {}
        while not self.forced.empty():
            symbol, direction = self.forced.get()
            forced[symbol] = direction

        now_ms = int(time.time() * 1000)  # イベント時刻（このティックが「起きた」時刻）
        ticks = []
        for symbol, name, _, vol in SYMBOLS:
            price = self.prices[symbol]
            # ランダムウォーク：前の価格に、小さなランダムの変化率を掛ける
            price *= math.exp(random.gauss(0, vol))

            # ときどき急変イベント（4〜8% の急騰・急落）
            direction = forced.get(symbol)
            if direction is None and random.random() < self.spike_rate:
                direction = random.choice([1, -1])
            if direction is not None:
                jump = random.uniform(0.04, 0.08) * direction
                price *= 1 + jump
                print(f"  ★ {symbol}（{name}）を{'急騰' if direction > 0 else '急落'}させました（{jump * 100:+.1f}%）")

            price = max(round(price, 1), 1.0)
            self.prices[symbol] = price
            ticks.append({
                "symbol": symbol,
                "name": name,
                "price": price,
                "volume": random.randint(1, 50) * 100,
                "event_ms": now_ms,
            })
        return ticks


def read_keyboard(market):
    """入力された銘柄を急変させる（別スレッドで動かす）。"""
    known = {s for s, _, _, _ in SYMBOLS}
    while True:
        try:
            line = input().strip().upper()
        except (EOFError, KeyboardInterrupt):
            return
        symbol = line.rstrip("-")
        if symbol in known:
            market.forced.put((symbol, -1 if line.endswith("-") else 1))
        elif line:
            print(f"  ? {line} という銘柄はありません（{', '.join(sorted(known))}）")


def put_ticks(kinesis, stream, ticks):
    records = [
        {"Data": json.dumps(t, ensure_ascii=False).encode("utf-8"), "PartitionKey": t["symbol"]}
        for t in ticks
    ]
    res = kinesis.put_records(StreamName=stream, Records=records)
    if res["FailedRecordCount"]:
        # 失敗したもの（スループット超過など）だけ、1 回だけ送り直す
        retry = [r for r, out in zip(records, res["Records"]) if "ErrorCode" in out]
        time.sleep(0.2)
        res = kinesis.put_records(StreamName=stream, Records=retry)
    return len(records) - res["FailedRecordCount"]


def main():
    parser = argparse.ArgumentParser(description="疑似マーケットのティックを Kinesis に送る")
    parser.add_argument("--stream", default="market-dashboard-ticks", help="送り先のストリーム名")
    parser.add_argument("--interval", type=float, default=0.5, help="ティックを送る間隔（秒）")
    parser.add_argument("--spike-rate", type=float, default=0.002, help="1 ティックあたりの急変の確率")
    parser.add_argument("--minutes", type=float, default=60, help="この分数が過ぎたら自動で止める（0 で無制限）")
    parser.add_argument("--dry-run", action="store_true", help="Kinesis に送らずに表示だけする")
    args = parser.parse_args()

    kinesis = None
    if not args.dry_run:
        import boto3  # --dry-run のときは boto3 がなくても動くように、ここで読み込む

        kinesis = boto3.client("kinesis")

    market = Market(args.spike_rate)
    threading.Thread(target=read_keyboard, args=(market,), daemon=True).start()

    print(f"{'（ドライラン）' if args.dry_run else args.stream + ' に'}送信を開始します。止めるときは Ctrl + C")
    print(f"銘柄の記号（例：MOCHI）を入力して Enter → 急騰、末尾に - を付けると（例：MOCHI-）→ 急落")

    started = time.time()
    sent = 0
    last_report = started
    try:
        while args.minutes <= 0 or time.time() - started < args.minutes * 60:
            ticks = market.step()
            if args.dry_run:
                print(json.dumps(ticks[0], ensure_ascii=False))
                sent += len(ticks)
            else:
                sent += put_ticks(kinesis, args.stream, ticks)

            if time.time() - last_report >= 10:
                prices = "  ".join(f"{t['symbol']} {t['price']:,.1f}" for t in ticks)
                print(f"[{time.strftime('%H:%M:%S')}] 送信 {sent} 件 | {prices}")
                last_report = time.time()
            time.sleep(args.interval)
        print(f"{args.minutes:g} 分たったので停止しました（--minutes で変更できます）")
    except KeyboardInterrupt:
        print("\n停止しました")
    print(f"合計 {sent} 件を送信しました")


if __name__ == "__main__":
    main()
