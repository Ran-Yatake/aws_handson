"""ゆのか温泉ナビに、いろいろな種類のアクセスを送るスクリプト（標準ライブラリだけで動く）

ログやメトリクスに「見るべきもの」を作るために使う。AWS の認証情報は不要。

使い方の例:
    python traffic.py http://203.0.113.10/                    # ふつうのアクセス（既定: mix を 60 回）
    python traffic.py http://203.0.113.10/ --mode notfound    # 404（存在しないページ）
    python traffic.py http://203.0.113.10/ --mode slow        # 遅いリクエスト（2〜5 秒）
    python traffic.py http://203.0.113.10/ --mode error --count 20   # 5xx（わざとのエラー）

モード:
    normal   … トップページと混雑状況 API（200）
    notfound … 存在しないページ（404）
    slow     … 混雑状況 API を ?slow=2〜5 で呼ぶ（200 だが遅い）
    error    … 混雑状況 API を ?fail=1 で呼ぶ（500）
    mix      … 上の 4 つを混ぜる（normal が多め）
"""

import argparse
import random
import sys
import time
import urllib.error
import urllib.request

# 404 用の「ありそうで無い」ページ（Logs Insights で上位を集計する練習用）
MISSING_PATHS = [
    "/spa/kawara.html",      # 古いリンク（いちばん多くする）
    "/spa/kawara.html",
    "/spa/kawara.html",
    "/event/2024-hanabi.html",
    "/event/2024-hanabi.html",
    "/coupon.html",
    "/images/map-old.png",
]


def build_request(base: str, mode: str) -> str:
    """モードに合わせて、アクセスする URL を 1 つ作る"""
    base = base.rstrip("/")
    if mode == "normal":
        return base + random.choice(["/", "/", "/cgi-bin/konzatsu"])
    if mode == "notfound":
        return base + random.choice(MISSING_PATHS)
    if mode == "slow":
        return base + f"/cgi-bin/konzatsu?slow={random.randint(2, 5)}"
    if mode == "error":
        return base + "/cgi-bin/konzatsu?fail=1"
    # mix：normal 60%・notfound 20%・slow 10%・error 10%
    picked = random.choices(["normal", "notfound", "slow", "error"], weights=[6, 2, 1, 1])[0]
    return build_request(base, picked)


def fetch(url: str, timeout: float) -> tuple[int, float]:
    """URL を 1 回開いて、(ステータスコード, かかった時間 ms) を返す。つながらなければ 0"""
    req = urllib.request.Request(url, headers={"User-Agent": "yunoka-traffic/1.0 (training)"})
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            res.read()
            status = res.status
    except urllib.error.HTTPError as e:  # 404 や 500 もここに来る（ログを作るのが目的なので正常）
        status = e.code
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        print(f"  つながりませんでした: {e}", file=sys.stderr)
        status = 0
    return status, (time.perf_counter() - start) * 1000


def main() -> int:
    parser = argparse.ArgumentParser(description="ゆのか温泉ナビにアクセスを送る（学習用）")
    parser.add_argument("url", help="サイトの URL（例: http://203.0.113.10/）")
    parser.add_argument("--mode", choices=["normal", "notfound", "slow", "error", "mix"], default="mix")
    parser.add_argument("--count", type=int, default=60, help="送る回数（既定 60、最大 1000）")
    parser.add_argument("--interval", type=float, default=0.5, help="1 回ごとの待ち時間（秒、既定 0.5）")
    parser.add_argument("--timeout", type=float, default=15.0, help="1 回のタイムアウト（秒）")
    args = parser.parse_args()

    if not args.url.startswith(("http://", "https://")):
        print("URL は http:// から書いてください", file=sys.stderr)
        return 2
    count = max(1, min(args.count, 1000))  # 送りすぎないように上限をつける

    summary: dict[int, int] = {}
    print(f"{args.url} に {count} 回アクセスします（モード: {args.mode}）。Ctrl+C で止まります。")
    try:
        for i in range(1, count + 1):
            url = build_request(args.url, args.mode)
            status, ms = fetch(url, args.timeout)
            summary[status] = summary.get(status, 0) + 1
            mark = "★" if status >= 500 or status == 0 else ("!" if status >= 400 else " ")
            print(f"{i:4d} {mark} {status:3d} {ms:7.0f} ms  {url}")
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print("\n途中で止めました。")

    print("\n■ ステータスごとの回数")
    for status in sorted(summary):
        label = "つながらない" if status == 0 else str(status)
        print(f"  {label}: {summary[status]} 回")
    return 0


if __name__ == "__main__":
    sys.exit(main())
