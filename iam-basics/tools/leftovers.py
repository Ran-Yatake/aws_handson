"""この教材で作ったものの消し残りを調べる（読むだけ。何も消さない）。

使い方:
    python leftovers.py

調べるもの:
    IAM のユーザー・グループ・ポリシー・ロール・インスタンスプロファイル（tsubame-* と iam-basics-*）
    S3 バケット（tsubame-files-* と iam-basics-files-*）
    IAM Access Analyzer のアナライザー（東京リージョン）
    EC2 インスタンス（tsubame-* の Name タグ・停止中を含む）
"""
import sys

import boto3
from botocore.exceptions import ClientError

PREFIXES = ("tsubame-", "iam-basics-")
REGION = "ap-northeast-1"


def ours(name):
    return name.startswith(PREFIXES)


def collect(session):
    found = []
    iam = session.client("iam")
    for page in iam.get_paginator("list_users").paginate():
        found += [("IAM ユーザー", u["UserName"]) for u in page["Users"] if ours(u["UserName"])]
    for page in iam.get_paginator("list_groups").paginate():
        found += [("IAM グループ", g["GroupName"]) for g in page["Groups"] if ours(g["GroupName"])]
    for page in iam.get_paginator("list_policies").paginate(Scope="Local"):
        found += [("カスタマー管理ポリシー", p["PolicyName"]) for p in page["Policies"] if ours(p["PolicyName"])]
    for page in iam.get_paginator("list_roles").paginate():
        found += [("IAM ロール", r["RoleName"]) for r in page["Roles"] if ours(r["RoleName"])]
    for page in iam.get_paginator("list_instance_profiles").paginate():
        found += [
            ("インスタンスプロファイル", p["InstanceProfileName"])
            for p in page["InstanceProfiles"]
            if ours(p["InstanceProfileName"])
        ]

    s3 = session.client("s3")
    found += [("S3 バケット", b["Name"]) for b in s3.list_buckets().get("Buckets", []) if ours(b["Name"])]

    aa = session.client("accessanalyzer", region_name=REGION)
    try:
        for a in aa.list_analyzers().get("analyzers", []):
            found.append((f"Access Analyzer（{a['type']}）", a["name"]))
    except ClientError as e:
        print(f"Access Analyzer は調べられませんでした: {e.response['Error']['Code']}")

    ec2 = session.client("ec2", region_name=REGION)
    res = ec2.describe_instances(
        Filters=[
            {"Name": "tag:Name", "Values": ["tsubame-*"]},
            {"Name": "instance-state-name", "Values": ["pending", "running", "stopping", "stopped"]},
        ]
    )
    for r in res.get("Reservations", []):
        for i in r["Instances"]:
            found.append(("EC2 インスタンス", f"{i['InstanceId']}（{i['State']['Name']}）"))
    return found


def main():
    found = collect(boto3.session.Session())
    if not found:
        print("この教材のリソースは見つかりませんでした。お疲れさまでした！")
        return 0
    print("まだ残っているもの:")
    for kind, name in found:
        print(f"  - {kind}: {name}")
    print("\nAccess Analyzer は、ほかの目的で作ったものなら残してかまいません（外部アクセスの分析は無料）。")
    return 1


if __name__ == "__main__":
    sys.exit(main())
