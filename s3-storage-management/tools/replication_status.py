"""レプリケーションの状態を、元のバケットとレプリカを見比べて表示する（読むだけ。05 章）。

使い方:
  python replication_status.py --source <東京のバケット> --replica <大阪のバケット>
"""
import argparse
import sys

import boto3
from botocore.exceptions import BotoCoreError, ClientError


def replica_state(osaka, bucket, key):
    try:
        head = osaka.head_object(Bucket=bucket, Key=key)
        return f"あり（{head.get('ReplicationStatus', '-')}）"
    except ClientError as e:
        if e.response["Error"]["Code"] in ("404", "NoSuchKey", "NotFound"):
            return "なし"
        raise


def main():
    p = argparse.ArgumentParser(description="レプリケーションの状態を見る（読むだけ）")
    p.add_argument("--source", required=True)
    p.add_argument("--replica", required=True)
    p.add_argument("--region", default="ap-northeast-1")
    p.add_argument("--replica-region", default="ap-northeast-3")
    args = p.parse_args()

    tokyo = boto3.client("s3", region_name=args.region)
    osaka = boto3.client("s3", region_name=args.replica_region)
    try:
        print("元の状態     大阪のレプリカ      キー")
        for page in tokyo.get_paginator("list_objects_v2").paginate(Bucket=args.source):
            for obj in page.get("Contents", []):
                head = tokyo.head_object(Bucket=args.source, Key=obj["Key"])
                # ReplicationStatus がない = ルールを作る前からある、またはルールの対象外
                status = head.get("ReplicationStatus", "対象外")
                print(f"{status:<12} {replica_state(osaka, args.replica, obj['Key']):<18} {obj['Key']}")
    except (BotoCoreError, ClientError) as e:
        sys.exit(f"エラー: {e}")


if __name__ == "__main__":
    main()
