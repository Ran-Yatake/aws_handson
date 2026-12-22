"""ALB の URL に一定間隔でアクセスし、「どのインスタンス・どの AZ が返したか」を表示する。

使い方:
    python watch_site.py http://hikari-alb-xxxx.ap-northeast-1.elb.amazonaws.com/
    python watch_site.py <URL> --interval 0.5 --count 40

Ctrl + C で止めると、インスタンスごとの回数の集計を表示します。
標準ライブラリだけで動きます（boto3 も AWS の認証情報も不要）。
"""
import argparse
import re
import sys
import time
import urllib.error
import urllib.request
from collections import Counter
from datetime import datetime

# トップページの <meta name="served-by" content="i-xxxx ap-northeast-1a"> を読む
SERVED_BY = re.compile(r'<meta name="served-by" content="([^"]+)"')


def fetch(url: str, timeout: float) -> tuple[str, str]:
    """(状態, 返したサーバー) を返す。"""
    req = urllib.request.Request(url, headers={"User-Agent": "hikari-watch/1.0", "Cache-Control": "no-cache"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            body = res.read().decode("utf-8", errors="replace")
            m = SERVED_BY.search(body)
            return str(res.status), (m.group(1) if m else "(不明)")
    except urllib.error.HTTPError as e:
        # 502 / 503 など：ALB は答えたが、元気なターゲットがいない
        return str(e.code), "(ALB がエラーを返した)"
    except Exception as e:  # タイムアウト・DNS がまだ引けない など
        return "ERR", f"({type(e).__name__})"


def main() -> int:
    p = argparse.ArgumentParser(description="ALB の負荷分散の様子を見る")
    p.add_argument("url", help="ALB の URL（http://...elb.amazonaws.com/）")
    p.add_argument("--interval", type=float, default=1.0, help="アクセスの間隔（秒）。既定 1.0")
    p.add_argument("--count", type=int, default=0, help="アクセスする回数。0 なら Ctrl + C まで続ける")
    p.add_argument("--timeout", type=float, default=5.0, help="1 回のタイムアウト（秒）")
    args = p.parse_args()

    tally: Counter[str] = Counter()
    n = 0
    print(f"{args.url} に {args.interval} 秒ごとにアクセスします（Ctrl + C で止める）")
    try:
        while args.count == 0 or n < args.count:
            n += 1
            status, server = fetch(args.url, args.timeout)
            mark = "OK" if status == "200" else "NG"
            print(f"{datetime.now():%H:%M:%S}  #{n:<4} {mark} {status:<4} {server}")
            tally[server if status == "200" else f"{status} {server}"] += 1
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print()

    print("\n--- 集計（返したサーバーごとの回数） ---")
    for server, count in tally.most_common():
        print(f"{count:>5} 回  {server}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
