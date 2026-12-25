"""後片付けの確認：この教材で作ったものが残っていないかを調べる。

★ 読むだけです。何も削除しません。削除はコンソール（08 章の手順）か `npx cdk destroy` で行います。
  （予算と Cost Explorer・異常検出は、残してよいので調べません）

使い方:
  python leftovers.py
  python leftovers.py --region ap-northeast-1
"""
import argparse

import boto3

import common  # noqa: F401  （画面の文字コードをそろえる）

MARKS = ("hayabusa", "cost-optimization-basics", "costoptimizationbasics")


def ours(*texts) -> bool:
    joined = " ".join(t or "" for t in texts).lower()
    return any(m in joined for m in MARKS)


def tag_text(tags) -> str:
    return " ".join(t["Value"] for t in tags or [])


def main() -> None:
    p = argparse.ArgumentParser(description="この教材のリソースの消し残りを調べる（読むだけ）")
    p.add_argument("--region", default="ap-northeast-1")
    region = p.parse_args().region
    found = 0

    def section(title: str, lines) -> None:
        nonlocal found
        print(f"■ {title}")
        for line in lines:
            found += 1
            print(f"  ★ {line}")
        print()

    print(f"■ リージョン: {region}\n")
    ec2 = boto3.client("ec2", region_name=region)
    section("EC2 インスタンス（動いている間ずっと課金）", [
        f"{i['InstanceId']}  {tag_text(i.get('Tags'))}  {i['State']['Name']}"
        for page in ec2.get_paginator("describe_instances").paginate()
        for r in page["Reservations"] for i in r["Instances"]
        if i["State"]["Name"] != "terminated" and ours(tag_text(i.get("Tags")))])
    section("Elastic IP（付いていなくても課金）", [
        f"{a['PublicIp']}  {tag_text(a.get('Tags'))}"
        for a in ec2.describe_addresses()["Addresses"] if ours(tag_text(a.get("Tags")))])
    section("EBS ボリューム", [
        f"{v['VolumeId']}  {tag_text(v.get('Tags'))}  {v['Size']} GiB  {v['State']}"
        for page in ec2.get_paginator("describe_volumes").paginate()
        for v in page["Volumes"] if ours(tag_text(v.get("Tags")))])
    section("EBS スナップショット", [
        f"{s['SnapshotId']}  {tag_text(s.get('Tags'))}  {s.get('Description', '')}"
        for page in ec2.get_paginator("describe_snapshots").paginate(OwnerIds=["self"])
        for s in page["Snapshots"] if ours(tag_text(s.get("Tags")), s.get("Description"))])
    section("セキュリティグループ・VPC（課金なし）", [
        *(f"{g['GroupId']}  {g['GroupName']}"
          for page in ec2.get_paginator("describe_security_groups").paginate()
          for g in page["SecurityGroups"] if ours(g["GroupName"], tag_text(g.get("Tags")))),
        *(f"{v['VpcId']}  {tag_text(v.get('Tags'))}"
          for v in ec2.describe_vpcs()["Vpcs"] if ours(tag_text(v.get("Tags"))))])

    scheduler = boto3.client("scheduler", region_name=region)
    section("EventBridge Scheduler のスケジュール（残すと毎日動き続ける）", [
        f"{s['Name']}  {s['State']}"
        for page in scheduler.get_paginator("list_schedules").paginate()
        for s in page["Schedules"] if ours(s["Name"])])
    lam = boto3.client("lambda", region_name=region)
    section("Lambda 関数", [
        f["FunctionName"] for page in lam.get_paginator("list_functions").paginate()
        for f in page["Functions"] if ours(f["FunctionName"])])
    logs = boto3.client("logs", region_name=region)
    section("CloudWatch Logs のロググループ", [
        g["logGroupName"] for page in logs.get_paginator("describe_log_groups").paginate()
        for g in page["logGroups"] if ours(g["logGroupName"])])
    s3 = boto3.client("s3", region_name=region)
    section("S3 バケット", [b["Name"] for b in s3.list_buckets()["Buckets"] if ours(b["Name"])])
    iam = boto3.client("iam")
    section("IAM ロール・ポリシー（課金なし。残すと、やり直すときに名前がぶつかる）", [
        *(r["RoleName"] for page in iam.get_paginator("list_roles").paginate()
          for r in page["Roles"] if ours(r["RoleName"])),
        *(x["PolicyName"] for page in iam.get_paginator("list_policies").paginate(Scope="Local")
          for x in page["Policies"] if ours(x["PolicyName"]))])
    cfn = boto3.client("cloudformation", region_name=region)
    stacks = []
    try:
        stacks = cfn.describe_stacks(StackName="CostOptimizationBasicsStack")["Stacks"]
    except cfn.exceptions.ClientError as e:
        if "does not exist" not in str(e):  # 権限や認証のエラーは隠さない
            raise
    section("CloudFormation スタック（CDK 版）", [f"{s['StackName']}  {s['StackStatus']}" for s in stacks])

    if found:
        print(f"★ {found} 個見つかりました。08 章の手順で削除してください。")
    else:
        print("この教材のリソースは見つかりませんでした。おつかれさまでした。")


if __name__ == "__main__":
    main()
