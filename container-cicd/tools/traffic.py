"""アプリにリクエストを送り、「どのバージョンが返事をしたか」と「エラーの数」を数える。

    python traffic.py                    # 見張りモード: 1 秒に数回アクセスし、5 秒ごとに集計を出す
    python traffic.py --test             # テスト用のリスナー（:8080）を見張る（06 章）
    python traffic.py load --threads 20 --minutes 5   # 負荷をかける（07 章のオートスケーリング）

※ 自分のアプリ（この教材で作った ALB）以外には使わないでください。
"""
import argparse
import collections
import json
import threading
import time
import urllib.error
import urllib.request

from stack_outputs import get

MAX_THREADS = 40  # 学習用の上限（大きすぎる負荷をかけない）


def fetch(url: str) -> tuple[int, dict]:
    try:
        with urllib.request.urlopen(url, timeout=5) as res:
            body = res.read()
            try:
                return res.status, json.loads(body)
            except ValueError:
                return res.status, {}
    except urllib.error.HTTPError as e:
        return e.code, {}
    except Exception:  # noqa: BLE001
        return 0, {}  # 0 = つながらなかった


def watch(base: str, interval: float) -> None:
    print(f"見張ります: {base}  （Ctrl + C で止める）")
    print("時刻      | 返事をしたバージョン（回数）                     | 状態コード")
    counts: collections.Counter = collections.Counter()
    codes: collections.Counter = collections.Counter()
    last = time.time()
    try:
        while True:
            # /api/version はエラーを起こさないので、どの版が返事をしたかが必ず分かる
            status, body = fetch(f"{base}/api/version")
            if status == 200:
                counts[f"{body.get('version')}（{body.get('release')}）"] += 1
            # /api/board は 06 章の「わざとエラー」の対象。エラーの数を数える
            status2, _ = fetch(f"{base}/api/board")
            codes[status2] += 1
            if time.time() - last >= 5:
                versions = "  ".join(f"{v}×{n}" for v, n in counts.most_common())
                code_text = " ".join(f"{c if c else '接続失敗'}×{n}" for c, n in sorted(codes.items()))
                print(f"{time.strftime('%H:%M:%S')}  | {versions:<48} | {code_text}")
                counts.clear()
                codes.clear()
                last = time.time()
            time.sleep(interval)
    except KeyboardInterrupt:
        print("止めました")


def load(base: str, threads: int, minutes: float) -> None:
    threads = min(threads, MAX_THREADS)
    end = time.time() + minutes * 60
    lock = threading.Lock()
    codes: collections.Counter = collections.Counter()
    tasks: collections.Counter = collections.Counter()

    def worker() -> None:
        while time.time() < end:
            # 呼び出しボード（HTML）は、テンプレートを組み立てるので CPU を使う
            status, _ = fetch(f"{base}/board")
            _, body = fetch(f"{base}/api/version")
            with lock:
                codes[status] += 1
                if body.get("taskId"):
                    tasks[body["taskId"]] += 1

    print(f"{threads} 本のスレッドで {minutes} 分間アクセスします: {base}（Ctrl + C で止める）")
    workers = [threading.Thread(target=worker, daemon=True) for _ in range(threads)]
    for w in workers:
        w.start()
    try:
        while any(w.is_alive() for w in workers):
            time.sleep(10)
            with lock:
                total = sum(codes.values())
                code_text = " ".join(f"{c if c else '接続失敗'}×{n}" for c, n in sorted(codes.items()))
                task_text = " ".join(f"{t}×{n}" for t, n in tasks.most_common())
                codes.clear()
                tasks.clear()
            print(f"{time.strftime('%H:%M:%S')}  10 秒で {total} 回（{total / 10:.0f} 回/秒）  {code_text}  タスク: {task_text}")
    except KeyboardInterrupt:
        print("止めました")


def main() -> None:
    parser = argparse.ArgumentParser(description="アプリにリクエストを送る")
    parser.add_argument("mode", nargs="?", choices=["watch", "load"], default="watch")
    parser.add_argument("--test", action="store_true", help="テスト用のリスナー（:8080）に送る")
    parser.add_argument("--url", help="送り先（省略するとスタックの出力から読む）")
    parser.add_argument("--interval", type=float, default=0.3, help="見張りモードの間隔（秒）")
    parser.add_argument("--threads", type=int, default=20, help=f"負荷モードのスレッド数（最大 {MAX_THREADS}）")
    parser.add_argument("--minutes", type=float, default=5, help="負荷モードの時間（分）")
    args = parser.parse_args()
    base = (args.url or get("TestUrl" if args.test else "AppUrl")).rstrip("/")
    if args.mode == "load":
        load(base, args.threads, args.minutes)
    else:
        watch(base, args.interval)


if __name__ == "__main__":
    main()
