"""06 章の実験用：/burn に続けてアクセスし、タスクの CPU をわざと忙しくする。

★ 自分の ALB（*.elb.amazonaws.com）か localhost にしか送れないようにしてあります。
標準ライブラリだけで動きます。

使い方:
  python3 load.py http://<ALB の DNS 名>
  python3 load.py http://<ALB の DNS 名> --minutes 8 --workers 8
"""
import argparse
import json
import sys
import threading
import time
import urllib.request
from urllib.parse import urlparse


def main() -> None:
    p = argparse.ArgumentParser(description="自分の ALB に負荷をかける（Auto Scaling の実験用）")
    p.add_argument("url")
    p.add_argument("--minutes", type=float, default=8, help="続ける時間（分）。最大 15")
    p.add_argument("--workers", type=int, default=8, help="同時にアクセスする数。最大 20")
    p.add_argument("--ms", type=int, default=200, help="1 回で使う CPU 時間（ミリ秒）。最大 500")
    args = p.parse_args()

    host = urlparse(args.url).hostname or ""
    if not (host.endswith(".elb.amazonaws.com") or host in ("localhost", "127.0.0.1")):
        sys.exit("自分の ALB（*.elb.amazonaws.com）以外には送れません。URL を確かめてください。")

    end = time.time() + min(args.minutes, 15) * 60
    target = f"{args.url.rstrip('/')}/burn?ms={args.ms}"
    lock = threading.Lock()
    stat = {"ok": 0, "ng": 0, "tasks": set()}
    stop = threading.Event()

    def worker() -> None:
        while time.time() < end and not stop.is_set():
            try:
                with urllib.request.urlopen(target, timeout=30) as res:
                    task = json.load(res)["task"][:8]
                with lock:
                    stat["ok"] += 1
                    stat["tasks"].add(task)
            except (OSError, ValueError, KeyError):
                with lock:
                    stat["ng"] += 1
                time.sleep(1)

    threads = [threading.Thread(target=worker, daemon=True) for _ in range(max(1, min(args.workers, 20)))]
    for t in threads:
        t.start()
    print(f"負荷をかけています（{len(threads)} 並列・最大 {min(args.minutes, 15):g} 分・Ctrl + C で終わり）")
    try:
        while any(t.is_alive() for t in threads):
            time.sleep(10)
            with lock:
                print(f"{time.strftime('%H:%M:%S')}  成功 {stat['ok']}  失敗 {stat['ng']}  "
                      f"直近 10 秒に答えたタスク {len(stat['tasks'])} 個", flush=True)
                stat["tasks"] = set()
    except KeyboardInterrupt:
        stop.set()
        print("\n止めました。")


if __name__ == "__main__":
    main()
