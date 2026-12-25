"""署名付き URL を作る・使う・期限切れを確かめる（06 章）。

使い方:
  python presign.py get   --bucket <バケット名> --key deliveries/wedding-001-web.png --expires 300
  python presign.py put   --bucket <バケット名> --key uploads/customer-001.png --expires 300
  python presign.py send  --url "<put で作った URL>" --file photos/uploads/customer-001.png
  python presign.py demo  --bucket <バケット名> --key deliveries/wedding-001-web.png

demo は、30 秒だけ有効な URL を作り、期限の前（200）と後（403）のアクセスを見比べる。
★ URL を知っている人は、期限まで誰でも使える。チャットや公開の場所に貼らないこと。
"""
import argparse
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError


def make_url(bucket, key, method, expires, region):
    s3 = boto3.client(
        "s3",
        region_name=region,
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": "virtual"},
            request_checksum_calculation="when_required",
        ),
    )
    return s3.generate_presigned_url(method, Params={"Bucket": bucket, "Key": key}, ExpiresIn=expires)


def request(url, data=None):
    """認証情報なしの、ふつうの HTTP でアクセスして、ステータスコードを返す"""
    req = urllib.request.Request(url, data=data, method="PUT" if data is not None else "GET")
    if data is not None:
        req.add_header("Content-Type", "image/png")
    try:
        with urllib.request.urlopen(req, timeout=60) as res:
            return res.status, len(res.read())
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        reason = body.split("<Message>")[1].split("</Message>")[0] if "<Message>" in body else ""
        return e.code, reason


def main():
    p = argparse.ArgumentParser(description="署名付き URL を作る・確かめる")
    p.add_argument("command", choices=["get", "put", "send", "demo"])
    p.add_argument("--bucket")
    p.add_argument("--key")
    p.add_argument("--expires", type=int, default=300, help="有効期間（秒。最長 604800 = 7 日）")
    p.add_argument("--url")
    p.add_argument("--file")
    p.add_argument("--region", default="ap-northeast-1")
    args = p.parse_args()

    if args.command == "send":
        if not (args.url and args.file):
            p.error("send には --url と --file が必要です")
        status, detail = request(args.url, Path(args.file).read_bytes())
        print(f"HTTP {status} {'アップロードできました' if status == 200 else detail}")
        return
    if not (args.bucket and args.key):
        p.error("--bucket と --key が必要です")
    if not 1 <= args.expires <= 604800:
        p.error("--expires は 1〜604800 で指定してください")

    try:
        if args.command in ("get", "put"):
            method = "get_object" if args.command == "get" else "put_object"
            print(make_url(args.bucket, args.key, method, args.expires, args.region))
            return
        url = make_url(args.bucket, args.key, "get_object", 30, args.region)
    except (BotoCoreError, ClientError) as e:
        sys.exit(f"エラー: {e}")

    plain = url.split("?")[0]
    print("1) 署名なしの URL          :", *request(plain))
    print("2) 署名付き URL（期限の前） :", *request(url))
    print("   35 秒待ちます…")
    time.sleep(35)
    print("3) 同じ URL（期限の後）     :", *request(url))


if __name__ == "__main__":
    main()
