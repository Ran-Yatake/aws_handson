"""06 章の実験用：/burn に続けてアクセスし、Pod の CPU をわざと忙しくする。

★ 自分の ALB（*.elb.amazonaws.com）か localhost にしか送れないようにしてあります。
標準ライブラリだけで動きます。

使い方:
  python tools/load.py http://<ALB の DNS 名>
  python tools/load.py http://<ALB の DNS 名> --minutes 5 --workers 6
"""
import argparse
import json
import threading
import time
import urllib.request

from net_common import site


def main() -> None:
    p = argparse.ArgumentParser(description="自分のサイトに負荷をかける（HPA の実験用）")
    p.add_argument("url")
    p.add_argument("--minutes", type=float, default=5, help="続ける時間（分）。最大 15")
    p.add_argument("--workers", type=int, default=6, help="同時にアクセスする数。最大 20")
    p.add_argument("--ms", type=int, default=100, help="1 回で使う CPU 時間（ミリ秒）。最大 500")
    args = p.parse_args()

    minutes = min(args.minutes, 15)
    end = time.time() + minutes * 60
    target = f"{site(args.url)}/burn?ms={args.ms}"
    lock = threading.Lock()
    stat = {"ok": 0, "ng": 0, "pods": set()}
    stop = threading.Event()

    def worker() -> None:
        while time.time() < end and not stop.is_set():
            try:
                with urllib.request.urlopen(target, timeout=30) as res:
                    pod = json.load(res)["pod"]
                with lock:
                    stat["ok"] += 1
                    stat["pods"].add(pod)
            except (OSError, ValueError, KeyError):
                with lock:
                    stat["ng"] += 1
                time.sleep(1)

    threads = [threading.Thread(target=worker, daemon=True) for _ in range(max(1, min(args.workers, 20)))]
    for t in threads:
        t.start()
    print(f"負荷をかけています（{len(threads)} 並列・最大 {minutes:g} 分・Ctrl + C で終わり）")
    try:
        while any(t.is_alive() for t in threads):
            time.sleep(min(10, max(0.5, end - time.time())))
            with lock:
                print(f"{time.strftime('%H:%M:%S')}  成功 {stat['ok']}  失敗 {stat['ng']}  "
                      f"直近に答えた Pod {len(stat['pods'])} 個", flush=True)
                stat["pods"] = set()
    except KeyboardInterrupt:
        stop.set()
        print("\n止めました。")


if __name__ == "__main__":
    main()
