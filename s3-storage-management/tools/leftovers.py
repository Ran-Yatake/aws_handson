"""後片付けの確認：この教材で作ったものが、東京と大阪に残っていないかを調べる。

★ 読むだけです。何も削除しません。削除はコンソール（08 章の手順）か `npx cdk destroy --all` で行います。

使い方:
  python leftovers.py
"""
import argparse
import sys

import boto3
from botocore.exceptions import BotoCoreError, ClientError

MARKS = ("namioto", "s3-storage-management", "s3storagemain", "s3storagereplica")


def ours(text):
    t = (text or "").lower()
    return any(m in t for m in MARKS)


def main():
    p = argparse.ArgumentParser(description="この教材のリソースの消し残りを調べる（読むだけ）")
    p.add_argument("--regions", nargs="+", default=["ap-northeast-1", "ap-northeast-3"])
    args = p.parse_args()
    found = 0

    def star(text):
        nonlocal found
        found += 1
        print(f"  ★ {text}")

    try:
        print("■ S3 バケット（全リージョン。中身の保存に課金）")
        for b in boto3.client("s3", region_name=args.regions[0]).list_buckets()["Buckets"]:
            if ours(b["Name"]):
                star(b["Name"])

        print("\n■ IAM ロールとカスタマー管理ポリシー（全リージョン共通。課金なし）")
        iam = boto3.client("iam")
        source_marks = MARKS + ("s3crr_role_for_",)  # レプリケーションの画面で自動で作られるロールの名前
        for page in iam.get_paginator("list_roles").paginate():
            for r in page["Roles"]:
                if any(m in r["RoleName"].lower() for m in source_marks):
                    star(f"ロール {r['RoleName']}")
        for page in iam.get_paginator("list_policies").paginate(Scope="Local"):
            for pol in page["Policies"]:
                if any(m in pol["PolicyName"].lower() for m in source_marks + ("s3crr_",)):
                    star(f"ポリシー {pol['PolicyName']}")

        for region in args.regions:
            print(f"\n■ リージョン: {region}")
            sqs = boto3.client("sqs", region_name=region)
            for page in sqs.get_paginator("list_queues").paginate():
                for url in page.get("QueueUrls", []):
                    if ours(url.rsplit("/", 1)[-1]):
                        star(f"SQS キュー {url.rsplit('/', 1)[-1]}")
            cfn = boto3.client("cloudformation", region_name=region)
            for page in cfn.get_paginator("describe_stacks").paginate():
                for s in page["Stacks"]:
                    if ours(s["StackName"]):
                        star(f"CloudFormation スタック {s['StackName']}（{s['StackStatus']}）")
            logs = boto3.client("logs", region_name=region)
            for page in logs.get_paginator("describe_log_groups").paginate(logGroupNamePrefix="/aws/lambda/"):
                for g in page["logGroups"]:
                    if ours(g["logGroupName"]):
                        star(f"ロググループ {g['logGroupName']}")
    except (BotoCoreError, ClientError) as e:
        sys.exit(f"エラー: {e}")

    print()
    if found:
        print(f"{found} 個残っています。08 章の手順で削除してください。")
    else:
        print("この教材のリソースは見つかりませんでした。おつかれさまでした。")


if __name__ == "__main__":
    main()
