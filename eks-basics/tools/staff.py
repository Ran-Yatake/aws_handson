"""04 章の実験用：店員用のページ /staff を、合言葉つきで開く（Secret が届いているかを確かめる）。

合言葉は画面に出さずに入力します。標準ライブラリだけで動きます。

使い方:
  python tools/staff.py http://localhost:8000
"""
import argparse
import getpass
import json
import urllib.error
import urllib.request

from net_common import site


def main() -> None:
    p = argparse.ArgumentParser(description="店員用のページを合言葉つきで開く")
    p.add_argument("url")
    args = p.parse_args()
    url = site(args.url) + "/staff"
    key = getpass.getpass("合言葉: ")
    req = urllib.request.Request(url, headers={"X-Staff-Key": key})
    try:
        with urllib.request.urlopen(req, timeout=5) as res:
            print(f"HTTP {res.status}：{json.load(res)['memo']}")
    except urllib.error.HTTPError as e:
        print(f"HTTP {e.code}：{json.load(e).get('error', '')}")


if __name__ == "__main__":
    main()
