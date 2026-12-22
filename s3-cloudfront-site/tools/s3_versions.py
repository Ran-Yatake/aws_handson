"""S3 のオブジェクトの版（バージョン）を一覧し、前の版に戻す。

使い方:
    python s3_versions.py list    --bucket <バケット名> --key index.html
    python s3_versions.py restore --bucket <バケット名> --key index.html --version-id <戻したい版の ID>

restore は「指定した版をコピーして、新しい最新版にする」方法で戻す（古い版は消さない）。
バケットのバージョニングが有効になっている必要がある（06 章）。
"""
import argparse
import sys

import boto3
from botocore.exceptions import ClientError


def list_versions(s3, bucket, key):
    """key の版を新しい順に表示する"""
    res = s3.list_object_versions(Bucket=bucket, Prefix=key)
    rows = []
    for v in res.get("Versions", []):
        if v["Key"] == key:
            rows.append((v["LastModified"], v["VersionId"], v["Size"], "最新" if v["IsLatest"] else "", "版"))
    for m in res.get("DeleteMarkers", []):
        if m["Key"] == key:
            rows.append((m["LastModified"], m["VersionId"], 0, "最新" if m["IsLatest"] else "", "削除マーカー"))
    if not rows:
        print(f"{key} の版が見つかりません。")
        return
    rows.sort(key=lambda r: r[0], reverse=True)
    print(f"{'更新日時 (UTC)':<26}{'バージョン ID':<36}{'サイズ':>8}  種類")
    for modified, vid, size, latest, kind in rows:
        print(f"{modified:%Y-%m-%d %H:%M:%S}{'':<7}{vid:<36}{size:>8}  {kind} {latest}")


def restore(s3, bucket, key, version_id):
    """指定した版をコピーして最新版にする"""
    head = s3.head_object(Bucket=bucket, Key=key, VersionId=version_id)
    s3.copy_object(
        Bucket=bucket,
        Key=key,
        CopySource={"Bucket": bucket, "Key": key, "VersionId": version_id},
        MetadataDirective="COPY",  # Content-Type や Cache-Control もそのまま引き継ぐ
    )
    print(f"{key} を版 {version_id}（{head['LastModified']:%Y-%m-%d %H:%M:%S} UTC）の内容に戻しました。")
    print("CloudFront にキャッシュが残っている場合は、無効化（05 章）をしてください。")


def main():
    parser = argparse.ArgumentParser(description="S3 のオブジェクトの版を見る・戻す")
    parser.add_argument("command", choices=["list", "restore"])
    parser.add_argument("--bucket", required=True)
    parser.add_argument("--key", default="index.html")
    parser.add_argument("--version-id")
    parser.add_argument("--region", default="ap-northeast-1")
    args = parser.parse_args()

    s3 = boto3.client("s3", region_name=args.region)
    try:
        if args.command == "list":
            list_versions(s3, args.bucket, args.key)
        else:
            if not args.version_id:
                print("restore には --version-id が必要です（list で確認できます）。", file=sys.stderr)
                sys.exit(1)
            restore(s3, args.bucket, args.key, args.version_id)
    except ClientError as e:
        print(f"エラー: {e.response['Error']['Code']} - {e.response['Error']['Message']}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
