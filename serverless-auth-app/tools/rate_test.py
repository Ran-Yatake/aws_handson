"""WAF のレート制限（1 つの IP から /api/ へのリクエスト数の上限）が効く様子を見る。

使い方:
    python rate_test.py                 # 既定: 0.25 秒ごとに 2 分間、/api/health を呼ぶ
    python rate_test.py --seconds 180 --interval 0.2

5 秒ごとに、返ってきたステータスコードの数を表示します。
200 が続いたあと、上限を超えてしばらくすると 429（WAF がブロック）に変わります。
"""
import argparse
import collections
import time
import urllib.error
import urllib.request

import stack_outputs


def call(url: str) -> int:
    try:
        with urllib.request.urlopen(url, timeout=10) as res:
            res.read()
            return res.status
    except urllib.error.HTTPError as err:
        return err.code
    except urllib.error.URLError:
        return 0  # つながらなかった


def main():
    parser = argparse.ArgumentParser(description="WAF のレート制限の実験")
    parser.add_argument("--seconds", type=int, default=120, help="続ける秒数（既定 120）")
    parser.add_argument("--interval", type=float, default=0.25, help="リクエストの間隔（秒、既定 0.25 = 1 分に約 240 回）")
    parser.add_argument("--path", default="/api/health")
    args = parser.parse_args()
    if args.interval < 0.1:
        raise SystemExit("--interval は 0.1 以上にしてください（AWS や回線に負荷をかけすぎないため）。")

    url = stack_outputs.get("SiteUrl").rstrip("/") + args.path
    print(f"{url} を {args.interval} 秒ごとに {args.seconds} 秒間呼びます（Ctrl+C で止める）")
    start = time.time()
    window = collections.Counter()
    total = collections.Counter()
    last_print = start
    first_block = None
    try:
        while time.time() - start < args.seconds:
            status = call(url)
            window[status] += 1
            total[status] += 1
            if status == 429 and first_block is None:
                first_block = time.time() - start
            now = time.time()
            if now - last_print >= 5:
                elapsed = int(now - start)
                summary = "  ".join(f"{k}: {v}" for k, v in sorted(window.items()))
                print(f"[{elapsed:4d} 秒] {summary}")
                window.clear()
                last_print = now
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print("\n止めました。")
    print("\n=== 合計 ===")
    for k, v in sorted(total.items()):
        print(f"  {k}: {v} 回")
    if first_block is not None:
        print(f"最初に 429 が返ったのは、開始から約 {first_block:.0f} 秒後でした。")
    else:
        print("429 は返りませんでした（WAF なしでデプロイしたか、上限に届いていません）。")


if __name__ == "__main__":
    main()
