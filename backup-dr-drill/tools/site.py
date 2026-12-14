"""サイト（S3 の index.html）を、ブラウザで開くための URL を作る。

    python site.py               # 東京のバケットのページ + 東京の API
    python site.py --region osaka  # 大阪のレプリカのページ + 大阪の API

バケットは公開していません。そのかわり、1 時間だけ使える「署名付き URL」を作ります。
API の URL は「#api=...」（URL のフラグメント）でページに渡します（フラグメントはサーバーに送られないので署名を壊しません）。
本番では、CloudFront（OAC）でサイトを配信します（09 章）。
"""
import argparse
import urllib.parse

import boto3
from botocore.config import Config

from common import DR_REGION, PRIMARY_REGION, assert_drill_bucket, out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--region", choices=["tokyo", "osaka"], default="tokyo")
    ap.add_argument("--minutes", type=int, default=60)
    args = ap.parse_args()

    if args.region == "tokyo":
        bucket, region, api = out("primary", "SiteBucketName"), PRIMARY_REGION, out("primary", "ApiUrl")
    else:
        bucket, region, api = out("primary", "ReplicaBucketName"), DR_REGION, out("dr", "ApiUrl")
    assert_drill_bucket(bucket)
    s3 = boto3.client("s3", region_name=region,
                      config=Config(signature_version="s3v4", s3={"addressing_style": "virtual"}))
    url = s3.generate_presigned_url("get_object", Params={"Bucket": bucket, "Key": "index.html"},
                                    ExpiresIn=args.minutes * 60)
    print(f"{args.region} のサイト（{args.minutes} 分だけ有効）:\n")
    print(url + "#api=" + urllib.parse.quote(api, safe=""))


if __name__ == "__main__":
    main()
