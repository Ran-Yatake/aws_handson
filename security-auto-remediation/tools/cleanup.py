"""break.py で作った設定ミスの残りを片付ける（08 章では cdk destroy の前に必ず実行する）。

    python cleanup.py          # 何を片付けるかを表示するだけ
    python cleanup.py --yes    # 実際に片付ける

片付けるもの（教材のタグ付きのリソースだけ）
  - 練習用 IAM ユーザーのアクセスキーとインラインポリシー
    （残っていると cdk destroy で IAM ユーザーを消せず、DELETE_FAILED になる）
  - 練習用 SG の 0.0.0.0/0 → 22 番 のルール（自動修復が DRY_RUN のときなどに残る）
  - 練習用バケットのパブリックアクセスブロック（外れたままなら有効に戻す）
  - 隔離したダミー EC2 のセキュリティグループ（元に戻す）
"""
import argparse

import boto3
from botocore.exceptions import ClientError

from stack_outputs import REGION, get, is_owned, tags_to_dict

ec2 = boto3.client("ec2", region_name=REGION)
s3 = boto3.client("s3", region_name=REGION)
iam = boto3.client("iam")


def plan_iam(user: str) -> list[tuple[str, callable]]:
    steps = []
    if not is_owned(tags_to_dict(iam.list_user_tags(UserName=user).get("Tags"))):
        print(f"  {user} に教材のタグがありません。飛ばします。")
        return steps
    for k in iam.list_access_keys(UserName=user)["AccessKeyMetadata"]:
        kid = k["AccessKeyId"]
        steps.append((f"IAM: {user} のアクセスキー {kid[:8]}… を削除",
                      lambda kid=kid: iam.delete_access_key(UserName=user, AccessKeyId=kid)))
    for name in iam.list_user_policies(UserName=user)["PolicyNames"]:
        steps.append((f"IAM: {user} のインラインポリシー {name} を削除",
                      lambda name=name: iam.delete_user_policy(UserName=user, PolicyName=name)))
    for pol in iam.list_attached_user_policies(UserName=user)["AttachedPolicies"]:
        steps.append((f"IAM: {user} から管理ポリシー {pol['PolicyName']} を外す",
                      lambda arn=pol["PolicyArn"]: iam.detach_user_policy(UserName=user, PolicyArn=arn)))
    return steps


def plan_sg(sg: str) -> list[tuple[str, callable]]:
    groups = ec2.describe_security_groups(GroupIds=[sg])["SecurityGroups"]
    if not groups or not is_owned(tags_to_dict(groups[0].get("Tags"))):
        return []
    rules = ec2.describe_security_group_rules(Filters=[{"Name": "group-id", "Values": [sg]}])["SecurityGroupRules"]
    ids = [r["SecurityGroupRuleId"] for r in rules
           if not r.get("IsEgress") and (r.get("CidrIpv4") == "0.0.0.0/0" or r.get("CidrIpv6") == "::/0")]
    if not ids:
        return []
    return [(f"SG: {sg} のインターネット全体からの受信ルール {len(ids)} 個を削除",
             lambda: ec2.revoke_security_group_ingress(GroupId=sg, SecurityGroupRuleIds=ids))]


def plan_s3(bucket: str) -> list[tuple[str, callable]]:
    try:
        conf = s3.get_public_access_block(Bucket=bucket)["PublicAccessBlockConfiguration"]
    except ClientError:
        conf = {}
    if len(conf) == 4 and all(conf.values()):
        return []
    full = {k: True for k in ("BlockPublicAcls", "IgnorePublicAcls", "BlockPublicPolicy", "RestrictPublicBuckets")}
    return [(f"S3: {bucket} のパブリックアクセスブロックを有効に戻す",
             lambda: s3.put_public_access_block(Bucket=bucket, PublicAccessBlockConfiguration=full))]


def plan_ec2(instance_id: str) -> list[tuple[str, callable]]:
    if instance_id == "none":
        return []
    res = ec2.describe_instances(InstanceIds=[instance_id])
    inst = [i for r in res["Reservations"] for i in r["Instances"]][0]
    tags = tags_to_dict(inst.get("Tags"))
    prev = tags.get("PreviousSecurityGroups")
    if not is_owned(tags) or not prev:
        return []
    groups = prev.split(",")

    def restore():
        ec2.modify_instance_attribute(InstanceId=instance_id, Groups=groups)
        ec2.delete_tags(Resources=[instance_id], Tags=[{"Key": "PreviousSecurityGroups"}, {"Key": "IsolatedAt"}])
    return [(f"EC2: {instance_id} のセキュリティグループを元（{prev}）に戻す", restore)]


def main() -> None:
    p = argparse.ArgumentParser(description="練習で変えた設定を元に戻す")
    p.add_argument("--yes", action="store_true", help="実際に片付ける")
    args = p.parse_args()

    steps = []
    steps += plan_iam(get("PracticeUserName"))
    steps += plan_sg(get("PracticeSecurityGroupId"))
    steps += plan_s3(get("PracticeBucketName"))
    steps += plan_ec2(get("DummyInstanceId"))

    if not steps:
        print("片付けるものはありません。")
        return
    for label, _ in steps:
        print(("実行: " if args.yes else "予定: ") + label)
        if args.yes:
            _()
    if not args.yes:
        print("\n実際に片付けるには --yes を付けて実行してください。")
    else:
        print("\n片付けました。")


if __name__ == "__main__":
    main()
