"""バージョニングが有効なバケットを空にする（08 章）。

全バージョン・削除マーカー・未完了のマルチパートアップロードを、完全に削除する。
★ 元に戻せない。--delete を付けないと、数えるだけで何も消さない。
★ 安全のため、名前が namioto-photo で始まるバケットだけを対象にする。バケット自体は消さない。

使い方:
  python empty_bucket.py --bucket <バケット名>             # 数えるだけ
  python empty_bucket.py --bucket <バケット名> --delete    # 確認のあと、削除する
  大阪のバケットは --region ap-northeast-3 を付ける
"""
import argparse
import sys

import boto3
from botocore.exceptions import BotoCoreError, ClientError

SAFE_PREFIX = "namioto-photo"


def targets(s3, bucket):
    """削除する (キー, バージョン ID) を、1,000 個までのかたまりで返す"""
    for page in s3.get_paginator("list_object_versions").paginate(Bucket=bucket):
        versions, markers = page.get("Versions", []), page.get("DeleteMarkers", [])
        yield [{"Key": x["Key"], "VersionId": x["VersionId"]} for x in versions + markers], len(versions), len(markers)


def main():
    p = argparse.ArgumentParser(description="バージョニングが有効なバケットを空にする")
    p.add_argument("--bucket", required=True)
    p.add_argument("--region", default="ap-northeast-1")
    p.add_argument("--delete", action="store_true", help="実際に削除する（元に戻せない）")
    args = p.parse_args()
    if not args.bucket.startswith(SAFE_PREFIX):
        sys.exit(f"安全のため、{SAFE_PREFIX} で始まるバケットだけを対象にしています。")

    s3 = boto3.client("s3", region_name=args.region)
    try:
        pages = list(targets(s3, args.bucket))
        uploads = []
        for page in s3.get_paginator("list_multipart_uploads").paginate(Bucket=args.bucket):
            uploads += page.get("Uploads", [])
        print(f"{args.bucket}（{args.region}）")
        print(f"  バージョン: {sum(x[1] for x in pages)} 個")
        print(f"  削除マーカー: {sum(x[2] for x in pages)} 個")
        print(f"  未完了のマルチパートアップロード: {len(uploads)} 個")
        if not args.delete:
            print("数えただけです。消すときは --delete を付けてください。")
            return
        if input("完全に削除します。元に戻せません。続けるなら、バケット名を入力してください: ").strip() != args.bucket:
            sys.exit("名前が違うので、中止しました。何も消していません。")

        errors = 0
        for objects, _, _ in pages:
            if objects:
                res = s3.delete_objects(Bucket=args.bucket, Delete={"Objects": objects, "Quiet": True})
                for err in res.get("Errors", []):
                    errors += 1
                    print(f"  消せませんでした: {err.get('Key')} {err.get('Code')}")
        for up in uploads:
            s3.abort_multipart_upload(Bucket=args.bucket, Key=up["Key"], UploadId=up["UploadId"])
        if errors:
            sys.exit(f"{errors} 個が残っています。")
        print("空になりました。バケット自体は残っています（コンソールで削除してください）。")
    except (BotoCoreError, ClientError) as e:
        sys.exit(f"エラー: {e}")


if __name__ == "__main__":
    main()
