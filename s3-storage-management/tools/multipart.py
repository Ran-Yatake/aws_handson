"""マルチパートアップロードを、1 歩ずつ体験する（06 章）。

使い方:
  python multipart.py upload --bucket <バケット名> --key movies/wedding-movie.bin --file photos/movie/wedding-movie.bin
  python multipart.py upload ... --stop-after 2     # 2 個目のパートでわざと止める（未完了が残る）
  python multipart.py list   --bucket <バケット名>  # 未完了のアップロードの一覧
  python multipart.py abort  --bucket <バケット名>  # 未完了のアップロードをすべて中止して、パートを消す
"""
import argparse
import sys
from pathlib import Path

import boto3
from botocore.exceptions import BotoCoreError, ClientError

PART_SIZE = 5 * 1024 * 1024  # 最後のパート以外は 5 MiB 以上


def unfinished(s3, bucket):
    for page in s3.get_paginator("list_multipart_uploads").paginate(Bucket=bucket):
        yield from page.get("Uploads", [])


def parts_of(s3, bucket, up):
    parts = []
    for page in s3.get_paginator("list_parts").paginate(Bucket=bucket, Key=up["Key"], UploadId=up["UploadId"]):
        parts += page.get("Parts", [])
    return parts


def upload(s3, bucket, key, path, stop_after):
    upload_id = s3.create_multipart_upload(Bucket=bucket, Key=key)["UploadId"]
    print(f"① 開始 CreateMultipartUpload  UploadId={upload_id[:16]}…")
    done = []
    try:
        with open(path, "rb") as f:
            while chunk := f.read(PART_SIZE):
                number = len(done) + 1
                res = s3.upload_part(Bucket=bucket, Key=key, UploadId=upload_id, PartNumber=number, Body=chunk)
                done.append({"PartNumber": number, "ETag": res["ETag"]})
                print(f"② パート {number} UploadPart  {len(chunk) / 1024 / 1024:.1f} MiB")
                if stop_after and number >= stop_after:
                    print("★ わざとここで止めます。オブジェクトはまだ見えませんが、送ったパートは残っています。")
                    return
        s3.complete_multipart_upload(Bucket=bucket, Key=key, UploadId=upload_id, MultipartUpload={"Parts": done})
    except (BotoCoreError, ClientError):
        s3.abort_multipart_upload(Bucket=bucket, Key=key, UploadId=upload_id)
        print("エラーになったので、中止（AbortMultipartUpload）しました。")
        raise
    print(f"③ 完了 CompleteMultipartUpload  {key}（{len(done)} パート）")


def main():
    p = argparse.ArgumentParser(description="マルチパートアップロードを体験する")
    p.add_argument("command", choices=["upload", "list", "abort"])
    p.add_argument("--bucket", required=True)
    p.add_argument("--key")
    p.add_argument("--file")
    p.add_argument("--stop-after", type=int, default=0, help="このパートまで送ったら、わざと止める")
    p.add_argument("--region", default="ap-northeast-1")
    args = p.parse_args()

    s3 = boto3.client("s3", region_name=args.region)
    try:
        if args.command == "upload":
            if not (args.key and args.file):
                p.error("upload には --key と --file が必要です")
            if not Path(args.file).is_file():
                p.error(f"{args.file} がありません（先に make_photos.py を実行してください）")
            upload(s3, args.bucket, args.key, args.file, args.stop_after)
            return
        ups = list(unfinished(s3, args.bucket))
        for up in ups:
            size = sum(x["Size"] for x in parts_of(s3, args.bucket, up))
            print(f"未完了: {up['Key']}  開始 {up['Initiated']:%Y-%m-%d %H:%M} UTC  パートの合計 {size / 1024 / 1024:.1f} MiB")
            if args.command == "abort":
                s3.abort_multipart_upload(Bucket=args.bucket, Key=up["Key"], UploadId=up["UploadId"])
                print("  → 中止して、パートを消しました。")
        if not ups:
            print("未完了のマルチパートアップロードはありません。")
    except (BotoCoreError, ClientError) as e:
        sys.exit(f"エラー: {e}")


if __name__ == "__main__":
    main()
