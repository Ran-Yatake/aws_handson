"""オブジェクトのバージョンと削除マーカーを見る・元に戻す（04・05 章）。

使い方:
  python s3_versions.py list     --bucket <バケット名> [--prefix originals/]
  python s3_versions.py undelete --bucket <バケット名> --key originals/wedding-001.png
  python s3_versions.py restore  --bucket <バケット名> --key originals/wedding-001.png --version-id <ID>

undelete: 最新が削除マーカーのとき、その削除マーカーを消して、元のバージョンを見えるようにする。
restore : 指定したバージョンをコピーして、新しい最新バージョンにする（古いバージョンは消さない）。
大阪のバケットを見るときは --region ap-northeast-3 を付ける。
"""
import argparse
import sys

import boto3
from botocore.exceptions import BotoCoreError, ClientError


def all_versions(s3, bucket, prefix):
    rows = []
    for page in s3.get_paginator("list_object_versions").paginate(Bucket=bucket, Prefix=prefix):
        rows += [dict(v, Kind="版") for v in page.get("Versions", [])]
        rows += [dict(m, Kind="削除マーカー") for m in page.get("DeleteMarkers", [])]
    newest_first = sorted(rows, key=lambda r: r["LastModified"], reverse=True)
    newest_first.sort(key=lambda r: (r["Key"], not r["IsLatest"]))
    return newest_first


def show(s3, bucket, prefix):
    rows = all_versions(s3, bucket, prefix)
    if not rows:
        print("バージョンも削除マーカーもありません。")
        return
    current = None
    for r in rows:
        if r["Key"] != current:
            current = r["Key"]
            print(f"\n{current}")
        mark = "最新" if r["IsLatest"] else "　　"
        size = f"{r['Size']:>10,} B  {r.get('StorageClass', '')}" if r["Kind"] == "版" else ""
        print(f"  {mark} {r['LastModified']:%Y-%m-%d %H:%M:%S} UTC  {r['VersionId']}  {r['Kind']} {size}")
    markers = sum(r["Kind"] == "削除マーカー" for r in rows)
    print(f"\n合計: 版 {len(rows) - markers} 個、削除マーカー {markers} 個")


def undelete(s3, bucket, key):
    latest = [r for r in all_versions(s3, bucket, key) if r["Key"] == key and r["IsLatest"]]
    if not latest:
        sys.exit(f"{key} は見つかりません。")
    if latest[0]["Kind"] != "削除マーカー":
        sys.exit(f"{key} の最新は削除マーカーではありません（削除されていません）。")
    s3.delete_object(Bucket=bucket, Key=key, VersionId=latest[0]["VersionId"])
    print(f"削除マーカー {latest[0]['VersionId']} を消しました。{key} がまた見えるようになります。")


def restore(s3, bucket, key, version_id):
    # copy() は 5 GB を超えるオブジェクトも、自動でマルチパートコピーにしてくれる
    s3.copy({"Bucket": bucket, "Key": key, "VersionId": version_id}, bucket, key)
    print(f"{key} を、バージョン {version_id} の内容に戻しました（新しい最新バージョンができました）。")


def main():
    p = argparse.ArgumentParser(description="S3 のバージョンを見る・戻す")
    p.add_argument("command", choices=["list", "undelete", "restore"])
    p.add_argument("--bucket", required=True)
    p.add_argument("--prefix", default="", help="list で絞り込む先頭の文字")
    p.add_argument("--key")
    p.add_argument("--version-id")
    p.add_argument("--region", default="ap-northeast-1")
    args = p.parse_args()
    if args.command != "list" and not args.key:
        p.error("--key が必要です")
    if args.command == "restore" and not args.version_id:
        p.error("restore には --version-id が必要です（list で確認できます）")

    s3 = boto3.client("s3", region_name=args.region)
    try:
        if args.command == "list":
            show(s3, args.bucket, args.prefix)
        elif args.command == "undelete":
            undelete(s3, args.bucket, args.key)
        else:
            restore(s3, args.bucket, args.key, args.version_id)
    except (BotoCoreError, ClientError) as e:
        sys.exit(f"エラー: {e}")


if __name__ == "__main__":
    main()
