"""05 章：Connect の管理画面で作ったウィジェットのコードを、お客様役のページに置く。

1. 管理画面で作ったウィジェットのコード（<script> 〜 </script>）を、そのまま
   web/widget-snippet.html という名前で保存する（このファイルは配布・提出しない）
2. python publish_widget.py
"""
import argparse
import os
import re
import sys

from stack_outputs import outputs, session

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT = os.path.join(HERE, "..", "web", "widget-snippet.html")


def main():
    p = argparse.ArgumentParser(description="ウィジェットのコードを S3 に置く")
    p.add_argument("snippet", nargs="?", default=DEFAULT, help="ウィジェットのコードを保存したファイル")
    args = p.parse_args()

    if not os.path.exists(args.snippet):
        sys.exit(f"{args.snippet} がありません。管理画面のウィジェットのコードを保存してください（05 章）。")
    html = open(args.snippet, encoding="utf-8").read()
    # <script> の中身だけを取り出して、1 つの JavaScript のファイルにする
    bodies = [b.strip() for b in re.findall(r"<script[^>]*>(.*?)</script>", html, flags=re.S | re.I) if b.strip()]
    js = "\n".join(bodies) if bodies else html.strip()
    if "amazon_connect" not in js:
        sys.exit("amazon_connect の文字が見つかりません。ウィジェットのコードを丸ごと貼り付けたか確かめてください。")

    out = outputs()
    session().client("s3").put_object(
        Bucket=out["SiteBucketName"], Key="widget.js", Body=js.encode("utf-8"),
        ContentType="application/javascript; charset=utf-8", CacheControl="no-cache",
    )
    print(f"widget.js を置きました（{len(js)} 文字）。")
    print(f"お客様役のページ：{out['SiteUrl']}  を開き、右下のボタンを押してください。")


if __name__ == "__main__":
    main()
