"""お店のサイトに 1 秒ごとにアクセスし、どの Pod（どの版）が答えたかを表示する。

負荷分散・自動復旧・ローリング更新のとき、「止まらずに切り替わるか」を目で見るための道具です。
標準ライブラリだけで動きます。

使い方:
  python tools/watch.py http://<ALB の DNS 名>
  python tools/watch.py http://<ALB の DNS 名> --interval 0.5
"""
import argparse
import collections
import json
import time
import urllib.error
import urllib.request

from net_common import site


def main() -> None:
    p = argparse.ArgumentParser(description="どの Pod が答えたかを 1 秒ごとに表示する")
    p.add_argument("url")
    p.add_argument("--interval", type=float, default=1.0, help="間隔（秒）。既定 1")
    args = p.parse_args()
    url = site(args.url) + "/whoami"
    count: collections.Counter = collections.Counter()
    print(f"{url} を見ています（Ctrl + C で終わり）")
    try:
        while True:
            now = time.strftime("%H:%M:%S")
            try:
                with urllib.request.urlopen(url, timeout=5) as res:
                    d = json.load(res)
                key = f"{d['version']} / {d['season']} / {d['pod']}"
                print(f"{now}  OK   {key}", flush=True)
            except urllib.error.HTTPError as e:
                key = f"エラー HTTP {e.code}"
                print(f"{now}  NG   {key}", flush=True)
            except (OSError, ValueError, KeyError) as e:
                key = "エラー（つながらない）"
                print(f"{now}  NG   {key} {e}", flush=True)
            count[key] += 1
            time.sleep(max(0.2, args.interval))
    except KeyboardInterrupt:
        print("\n■ 集計（版 / 季節 / Pod：回数）")
        for key, n in count.most_common():
            print(f"  {key}：{n}")


if __name__ == "__main__":
    main()
