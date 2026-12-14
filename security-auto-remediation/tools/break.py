"""わざと設定ミスを作る（教材のスタックが作った練習用のリソースだけ）。

    python break.py ssh     # 練習用 SG に「0.0.0.0/0 から 22 番」を追加する
    python break.py s3      # 練習用バケットのパブリックアクセスブロックを外す（中身は空。公開するデータは置かない）
    python break.py iam     # 練習用 IAM ユーザーに、アクセスキーと「すべて拒否」のポリシーを付ける
    python break.py all     # 3 つとも

安全のため、
  - 操作する前に、相手に教材のタグ（Project=security-auto-remediation）が付いていることを確かめる
  - S3 はブロックを外すだけで、バケットポリシーや ACL で公開はしない（アカウントのブロックが有効なら公開されない）
  - IAM のアクセスキーの秘密の値は、表示も保存もしない（だれも使えない鍵になる）
  - IAM のポリシーは「すべて拒否」なので、付けても何の権限も増えない
元に戻すには cleanup.py を使う（自動修復が戻すものもある）。
"""
import argparse
import json

import boto3
from botocore.exceptions import ClientError

from stack_outputs import REGION, get, is_owned, tags_to_dict

ec2 = boto3.client("ec2", region_name=REGION)
s3 = boto3.client("s3", region_name=REGION)
iam = boto3.client("iam")

DENY_ALL = json.dumps({
    "Version": "2012-10-17",
    "Statement": [{"Sid": "DrillDenyAll", "Effect": "Deny", "Action": "*", "Resource": "*"}],
})
INLINE_POLICY_NAME = "drill-deny-all"


def guard(owned: bool, what: str) -> None:
    if not owned:
        raise SystemExit(f"{what} に教材のタグがありません。安全のため中止します。")


def break_ssh() -> None:
    sg = get("PracticeSecurityGroupId")
    groups = ec2.describe_security_groups(GroupIds=[sg])["SecurityGroups"]
    guard(bool(groups) and is_owned(tags_to_dict(groups[0].get("Tags"))), sg)
    try:
        ec2.authorize_security_group_ingress(GroupId=sg, IpPermissions=[{
            "IpProtocol": "tcp", "FromPort": 22, "ToPort": 22,
            "IpRanges": [{"CidrIp": "0.0.0.0/0", "Description": "drill: intentionally open SSH"}],
        }])
        print(f"[ssh] {sg} に 0.0.0.0/0 → 22 番 を追加しました（どのインスタンスにも付いていない SG です）")
    except ClientError as e:
        if e.response["Error"]["Code"] == "InvalidPermission.Duplicate":
            print(f"[ssh] {sg} には、すでに同じルールがあります")
        else:
            raise


def break_s3() -> None:
    bucket = get("PracticeBucketName")
    try:
        tags = tags_to_dict(s3.get_bucket_tagging(Bucket=bucket).get("TagSet"))
    except ClientError:
        tags = {}
    guard(is_owned(tags), bucket)
    objects = s3.list_objects_v2(Bucket=bucket, MaxKeys=1).get("KeyCount", 0)
    if objects:
        raise SystemExit(f"{bucket} にオブジェクトがあります。練習用のバケットは空のはずなので中止します。")
    s3.delete_public_access_block(Bucket=bucket)
    print(f"[s3]  {bucket} のパブリックアクセスブロックを外しました（バケットは空・公開のポリシーなし）")


def break_iam() -> None:
    user = get("PracticeUserName")
    tags = tags_to_dict(iam.list_user_tags(UserName=user).get("Tags"))
    guard(is_owned(tags), user)
    keys = iam.list_access_keys(UserName=user)["AccessKeyMetadata"]
    if keys:
        print(f"[iam] {user} には、すでにアクセスキーがあります（{keys[0]['AccessKeyId'][:8]}…）")
    else:
        key = iam.create_access_key(UserName=user)["AccessKey"]
        # ★ 秘密の値（SecretAccessKey）は表示しない・保存しない
        print(f"[iam] {user} にアクセスキーを作りました（ID: {key['AccessKeyId'][:8]}…・秘密の値は捨てました）")
    iam.put_user_policy(UserName=user, PolicyName=INLINE_POLICY_NAME, PolicyDocument=DENY_ALL)
    print(f"[iam] {user} にインラインポリシー {INLINE_POLICY_NAME}（すべて拒否）を直接付けました")


def main() -> None:
    p = argparse.ArgumentParser(description="教材のリソースに、わざと設定ミスを作る")
    p.add_argument("target", choices=["ssh", "s3", "iam", "all"])
    args = p.parse_args()
    if args.target in ("ssh", "all"):
        break_ssh()
    if args.target in ("s3", "all"):
        break_s3()
    if args.target in ("iam", "all"):
        break_iam()
    print()
    print("Config が変更を記録してルールを評価するまで、数分かかります。")
    print("様子は python status.py、記録は python audit.py で確認できます。")


if __name__ == "__main__":
    main()
