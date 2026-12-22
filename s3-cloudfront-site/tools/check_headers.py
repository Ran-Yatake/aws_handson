"""URL に何回かアクセスして、キャッシュに関係するヘッダーを表で見る。

使い方:
    python check_headers.py https://dxxxxxxxxxxxx.cloudfront.net/
    python check_headers.py https://dxxxxxxxxxxxx.cloudfront.net/assets/style.css --count 3 --interval 2
    python check_headers.py https://dxxxxxxxxxxxx.cloudfront.net/ --security   # セキュリティヘッダーも見る

標準ライブラリだけで動く（boto3 も AWS の認証情報も不要）。
"""
import argparse
import sys
import time
import urllib.error
import urllib.request

# キャッシュの様子を見るヘッダー
CACHE_HEADERS = ["x-cache", "age", "cache-control", "etag", "last-modified", "x-amz-cf-pop"]
# セキュリティヘッダー（06 章）
SECURITY_HEADERS = [
    "strict-transport-security",
    "x-content-type-options",
    "x-frame-options",
    "referrer-policy",
    "content-security-policy",
    "x-site-name",
    "server",
]


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """リダイレクト（301 など）を自動で追いかけずに、そのまま表示する"""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch(url):
    """URL を GET して (ステータス, ヘッダーの辞書) を返す"""
    opener = urllib.request.build_opener(NoRedirect)
    req = urllib.request.Request(url, headers={"User-Agent": "hidamari-check/1.0"})
    try:
        with opener.open(req, timeout=15) as res:
            return res.status, {k.lower(): v for k, v in res.headers.items()}
    except urllib.error.HTTPError as e:  # 3xx / 4xx / 5xx もヘッダーを見たい
        return e.code, {k.lower(): v for k, v in e.headers.items()}


def main():
    parser = argparse.ArgumentParser(description="キャッシュ・セキュリティのヘッダーを確認する")
    parser.add_argument("url", help="確認する URL（https://〜）")
    parser.add_argument("--count", type=int, default=2, help="アクセスする回数（既定 2）")
    parser.add_argument("--interval", type=float, default=1.0, help="アクセスの間隔（秒）")
    parser.add_argument("--security", action="store_true", help="セキュリティヘッダーも表示する")
    args = parser.parse_args()

    if not args.url.startswith(("http://", "https://")):
        print("URL は http:// か https:// で始めてください。", file=sys.stderr)
        sys.exit(1)

    names = CACHE_HEADERS + (SECURITY_HEADERS if args.security else [])
    for i in range(1, args.count + 1):
        try:
            status, headers = fetch(args.url)
        except urllib.error.URLError as e:
            print(f"接続できませんでした: {e.reason}", file=sys.stderr)
            sys.exit(1)
        print(f"--- {i} 回目  HTTP {status}")
        if "location" in headers:
            print(f"  {'location':<28}: {headers['location']}")
        for name in names:
            print(f"  {name:<28}: {headers.get(name, '(なし)')}")
        if i < args.count:
            time.sleep(args.interval)

    print()
    print("ヒント: x-cache が 'Hit from cloudfront' ならエッジのキャッシュから返っています。")
    print("       age はキャッシュに入ってからの秒数です。")


if __name__ == "__main__":
    main()
