"""お店のサイトに 1 秒ごとにアクセスし、どのタスク（どの版）が答えたかを表示する。

負荷分散・自動復旧・ローリング更新のとき、「止まらずに切り替わるか」を目で見るための道具です。
標準ライブラリだけで動きます。

使い方:
  python3 watch.py http://<ALB の DNS 名>
  python3 watch.py http://<ALB の DNS 名> --interval 0.5
"""
import argparse
import collections
import json
import time
import urllib.error
import urllib.request


def main() -> None:
    p = argparse.ArgumentParser(description="どのタスクが答えたかを 1 秒ごとに表示する")
    p.add_argument("url", help="例: http://mamezo-alb-xxxx.ap-northeast-1.elb.amazonaws.com")
    p.add_argument("--interval", type=float, default=1.0, help="間隔（秒）。既定 1")
    args = p.parse_args()
    url = args.url.rstrip("/") + "/whoami"
    interval = max(0.2, args.interval)
    count: collections.Counter = collections.Counter()
    print(f"{url} を見ています（Ctrl + C で終わり）")
    try:
        while True:
            now = time.strftime("%H:%M:%S")
            try:
                with urllib.request.urlopen(url, timeout=5) as res:
                    d = json.load(res)
                key = f"{d['version']} / {d['task'][:8]} / {d['az']}"
                print(f"{now}  OK   {key}", flush=True)
            except urllib.error.HTTPError as e:
                key = f"エラー HTTP {e.code}"
                print(f"{now}  NG   {key}", flush=True)
            except (OSError, ValueError) as e:
                key = "エラー（つながらない）"
                print(f"{now}  NG   {key} {e}", flush=True)
            count[key] += 1
            time.sleep(interval)
    except KeyboardInterrupt:
        print("\n■ 集計（版 / タスク / AZ：回数）")
        for key, n in count.most_common():
            print(f"  {key}：{n}")


if __name__ == "__main__":
    main()
