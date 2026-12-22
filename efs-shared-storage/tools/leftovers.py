"""後片付けの確認：課金が続くもの（EC2・EBS・スナップショット・EFS・S3・AWS Backup）が残っていないかを調べる。

★ 読むだけです。何も削除しません。削除はコンソール（08 章の手順）で行います。

使い方:
  python leftovers.py                 # 東京リージョン（ap-northeast-1）を調べる
  python leftovers.py --region us-east-1

学習用のアカウントで使う前提で、そのリージョンにある自分のものを「すべて」表示します。
名前やタグに kamome / efs-shared-storage を含むものには ★ を付けます。
"""
import argparse

import boto3
from botocore.exceptions import ClientError

MARKS = ("kamome", "efs-shared-storage", "efssharedstorage")


def name_of(tags) -> str:
    for t in tags or []:
        if t.get("Key") == "Name":
            return t.get("Value", "")
    return ""


def is_ours(*texts) -> bool:
    joined = " ".join(t or "" for t in texts).lower()
    return any(m in joined for m in MARKS)


def star(flag: bool) -> str:
    return "★" if flag else "  "


def main() -> None:
    parser = argparse.ArgumentParser(description="課金が続くリソースの消し残りを調べる（読むだけ）")
    parser.add_argument("--region", default="ap-northeast-1")
    args = parser.parse_args()

    ec2 = boto3.client("ec2", region_name=args.region)
    efs = boto3.client("efs", region_name=args.region)
    s3 = boto3.client("s3", region_name=args.region)
    backup = boto3.client("backup", region_name=args.region)
    found = 0
    print(f"■ リージョン: {args.region}\n")

    # 1) インスタンス（終了済み以外）
    print("■ EC2 インスタンス（終了済みは除く）")
    filters = [{"Name": "instance-state-name", "Values": ["pending", "running", "stopping", "stopped"]}]
    for page in ec2.get_paginator("describe_instances").paginate(Filters=filters):
        for r in page["Reservations"]:
            for i in r["Instances"]:
                n = name_of(i.get("Tags"))
                found += 1
                print(f"  {star(is_ours(n, str(i.get('Tags'))))} {i['InstanceId']}  {i['State']['Name']:8}  "
                      f"{i['Placement']['AvailabilityZone']}  名前={n or '-'}")
    print()

    # 2) EBS ボリューム（どこにも付いていない available のもの）
    print("■ EBS ボリューム（どのインスタンスにも付いていないもの）")
    for v in ec2.describe_volumes(Filters=[{"Name": "status", "Values": ["available"]}])["Volumes"]:
        n = name_of(v.get("Tags"))
        found += 1
        print(f"  {star(is_ours(n))} {v['VolumeId']}  {v['Size']} GiB  {v['VolumeType']}  "
              f"{v['AvailabilityZone']}  名前={n or '-'}")
    print()

    # 3) 自分のスナップショット
    print("■ 自分のスナップショット")
    for page in ec2.get_paginator("describe_snapshots").paginate(OwnerIds=["self"]):
        for s in page["Snapshots"]:
            n = name_of(s.get("Tags"))
            found += 1
            print(f"  {star(is_ours(n, s.get('Description')))} {s['SnapshotId']}  {s['VolumeSize']} GiB  "
                  f"名前={n or '-'}  説明={(s.get('Description') or '-')[:40]}")
    print()

    # 4) EFS ファイルシステム（保存している量に課金）
    print("■ EFS ファイルシステム")
    for page in efs.get_paginator("describe_file_systems").paginate():
        for fs in page["FileSystems"]:
            n = fs.get("Name") or name_of(fs.get("Tags"))
            size_mib = fs.get("SizeInBytes", {}).get("Value", 0) / 1024 / 1024
            found += 1
            print(f"  {star(is_ours(n, str(fs.get('Tags'))))} {fs['FileSystemId']}  {fs['LifeCycleState']:9}  "
                  f"約 {size_mib:.1f} MiB  マウントターゲット={fs.get('NumberOfMountTargets', 0)}  名前={n or '-'}")
    print()

    # 5) S3 バケット（教材のものだけ表示。バケットの一覧はリージョンに関係なく全部返る）
    print("■ S3 バケット（名前に kamome / efs-shared-storage を含むもの）")
    for b in s3.list_buckets().get("Buckets", []):
        if is_ours(b["Name"]):
            found += 1
            print(f"  ★ {b['Name']}  作成={b['CreationDate']:%Y-%m-%d}")
    print()

    # 6) AWS Backup の復旧ポイント（EFS の自動バックアップをオンにして作った場合に残る）
    print("■ AWS Backup の復旧ポイント（EFS の自動バックアップの消し残り）")
    try:
        for page in backup.get_paginator("list_backup_vaults").paginate():
            for vault in page["BackupVaultList"]:
                rp = backup.list_recovery_points_by_backup_vault(BackupVaultName=vault["BackupVaultName"])
                for p in rp.get("RecoveryPoints", []):
                    if p.get("ResourceType") != "EFS":
                        continue
                    found += 1
                    print(f"  ★ 金庫={vault['BackupVaultName']}  {p['RecoveryPointArn'].split(':')[-1]}  "
                          f"元={p.get('ResourceArn', '-').split('/')[-1]}  状態={p.get('Status', '-')}")
    except ClientError as e:
        print(f"  （調べられませんでした: {e.response['Error']['Code']}）")
    print()

    if found == 0:
        print("課金が続くものは見つかりませんでした。おつかれさまでした。")
    else:
        print(f"{found} 件見つかりました。★ は教材で作ったと思われるものです。08 章の順番で削除してください。")
        print("（★ が付いていないものは、ほかの用途で使っていないか確かめてから判断してください）")


if __name__ == "__main__":
    main()
