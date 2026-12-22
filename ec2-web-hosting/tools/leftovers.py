"""後片付けの確認：課金が続くもの（EC2・EBS・スナップショット・AMI・Elastic IP）が残っていないかを調べる。

★ 読むだけです。何も削除しません。削除はコンソール（08 章の手順）で行います。

使い方:
  python leftovers.py                 # 東京リージョン（ap-northeast-1）を調べる
  python leftovers.py --region us-east-1

学習用のアカウントで使う前提で、そのリージョンにある自分のものを「すべて」表示します。
名前やタグに komugido / ec2-web-hosting を含むものには ★ を付けます。
"""
import argparse

import boto3

MARKS = ("komugido", "ec2-web-hosting")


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
    found = 0
    print(f"■ リージョン: {args.region}\n")

    # 1) インスタンス（終了済み以外）
    print("■ EC2 インスタンス（終了済みは除く）")
    paginator = ec2.get_paginator("describe_instances")
    filters = [{"Name": "instance-state-name", "Values": ["pending", "running", "stopping", "stopped"]}]
    for page in paginator.paginate(Filters=filters):
        for r in page["Reservations"]:
            for i in r["Instances"]:
                n = name_of(i.get("Tags"))
                found += 1
                print(f"  {star(is_ours(n, str(i.get('Tags'))))} {i['InstanceId']}  {i['State']['Name']:8}  "
                      f"{i['InstanceType']}  名前={n or '-'}  パブリックIP={i.get('PublicIpAddress', '-')}")
    print()

    # 2) Elastic IP（付けていなくても課金される）
    print("■ Elastic IP（付けていなくても時間課金）")
    for a in ec2.describe_addresses()["Addresses"]:
        n = name_of(a.get("Tags"))
        attached = a.get("InstanceId") or a.get("NetworkInterfaceId")
        found += 1
        print(f"  {star(is_ours(n))} {a['PublicIp']}  割り当てID={a.get('AllocationId', '-')}  "
              f"付け先={attached or '（なし：付けていない）'}  名前={n or '-'}")
    print()

    # 3) EBS ボリューム（どこにも付いていない available のもの）
    print("■ EBS ボリューム（どのインスタンスにも付いていないもの）")
    for v in ec2.describe_volumes(Filters=[{"Name": "status", "Values": ["available"]}])["Volumes"]:
        n = name_of(v.get("Tags"))
        found += 1
        print(f"  {star(is_ours(n))} {v['VolumeId']}  {v['Size']} GiB  {v['VolumeType']}  名前={n or '-'}")
    print()

    # 4) 自分の AMI
    print("■ 自分で作った AMI（登録を解除するまで、裏のスナップショットに課金）")
    image_snapshots = set()  # AMI が使っているスナップショット
    our_snapshots = set()    # そのうち、教材の AMI が使っているもの
    for img in ec2.describe_images(Owners=["self"])["Images"]:
        ours = is_ours(img.get("Name"), name_of(img.get("Tags")))
        for bdm in img.get("BlockDeviceMappings", []):
            if "Ebs" in bdm and bdm["Ebs"].get("SnapshotId"):
                image_snapshots.add(bdm["Ebs"]["SnapshotId"])
                if ours:
                    our_snapshots.add(bdm["Ebs"]["SnapshotId"])
        found += 1
        print(f"  {star(ours)} {img['ImageId']}  "
              f"名前={img.get('Name', '-')}  作成={img.get('CreationDate', '-')[:10]}")
    print()

    # 5) 自分のスナップショット
    print("■ 自分のスナップショット")
    sp = ec2.get_paginator("describe_snapshots")
    for page in sp.paginate(OwnerIds=["self"]):
        for s in page["Snapshots"]:
            n = name_of(s.get("Tags"))
            used = "（AMI が使用中）" if s["SnapshotId"] in image_snapshots else ""
            found += 1
            ours = is_ours(n, s.get("Description"), str(s.get("Tags"))) or s["SnapshotId"] in our_snapshots
            print(f"  {star(ours)} {s['SnapshotId']}  {s['VolumeSize']} GiB  "
                  f"名前={n or '-'}  説明={(s.get('Description') or '-')[:50]}{used}")
    print()

    if found == 0:
        print("課金が続くものは見つかりませんでした。おつかれさまでした。")
    else:
        print(f"{found} 件見つかりました。★ は教材で作ったと思われるものです。08 章の順番で削除してください。")
        print("（★ が付いていないものは、ほかの用途で使っていないか確かめてから判断してください）")


if __name__ == "__main__":
    main()
