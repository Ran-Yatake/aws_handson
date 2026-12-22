"""こむぎ堂の Web サイトに、くり返しアクセスして様子を見るスクリプト（標準ライブラリだけで動く）。

使い方:
  python check_site.py http://203.0.113.10/
  python check_site.py http://203.0.113.10/ --count 10 --interval 3

表示するもの: HTTP のステータス・かかった時間・Server ヘッダー（Apache か nginx か）・
              ページを返したサーバー（インスタンス ID と AZ）
"""
import argparse
import re
import time
import urllib.error
import urllib.request

# ページの下にある「このページを返したサーバー：<code>i-xxxx</code>（<code>ap-northeast-1a</code>）」を読む
SERVED_BY = re.compile(r"このページを返したサーバー：<code>([^<]+)</code>（<code>([^<]+)</code>）")
TITLE = re.compile(r"<title>([^<]*)</title>")


def check_once(url: str, timeout: float) -> str:
    """1 回アクセスして、結果を 1 行の文字列で返す。"""
    started = time.time()
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "komugido-check/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as res:
            body = res.read().decode("utf-8", errors="replace")
            elapsed = (time.time() - started) * 1000
            server = res.headers.get("Server", "-")
            title = TITLE.search(body)
            served = SERVED_BY.search(body)
            served_text = f"{served.group(1)} ({served.group(2)})" if served else "（情報なし）"
            return (f"OK   {res.status}  {elapsed:6.0f} ms  Server={server}  "
                    f"title={title.group(1) if title else '-'}  返したサーバー={served_text}")
    except urllib.error.HTTPError as e:
        return f"NG   HTTP {e.code}（サーバーには届いたが、エラーが返った）"
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        reason = getattr(e, "reason", e)
        return f"NG   つながらない: {reason}（SG の 80 番・インスタンスの状態・URL を確認）"


def main() -> None:
    parser = argparse.ArgumentParser(description="Web サイトにくり返しアクセスして様子を見る")
    parser.add_argument("url", help="例: http://203.0.113.10/（https ではなく http）")
    parser.add_argument("--count", type=int, default=1, help="アクセスする回数（既定: 1）")
    parser.add_argument("--interval", type=float, default=2.0, help="間隔（秒、既定: 2）")
    parser.add_argument("--timeout", type=float, default=5.0, help="待つ時間（秒、既定: 5）")
    args = parser.parse_args()

    if args.url.startswith("https://"):
        print("注意: この教材のサイトは HTTPS ではなく HTTP（80 番）です。http:// で試してください。")

    for i in range(args.count):
        now = time.strftime("%H:%M:%S")
        print(f"[{now}] {check_once(args.url, args.timeout)}")
        if i < args.count - 1:
            time.sleep(args.interval)


if __name__ == "__main__":
    main()
