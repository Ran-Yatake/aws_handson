"""ダミー EC2 を止める・動かす・様子を見る（費用を抑えるため、ふだんは止めておく）。

    python dummy_ec2.py status
    python dummy_ec2.py stop      # 止める（止めている間はインスタンスの時間の費用がかからない。EBS の分はかかる）
    python dummy_ec2.py start     # 動かす（07 章の隔離は、止めたままでも試せる）

隔離したインスタンスを元に戻すには cleanup.py を使う。
"""
import argparse

import boto3

from stack_outputs import REGION, get, is_owned, tags_to_dict

ec2 = boto3.client("ec2", region_name=REGION)


def describe(iid: str) -> dict:
    return [i for r in ec2.describe_instances(InstanceIds=[iid])["Reservations"] for i in r["Instances"]][0]


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("command", choices=["status", "stop", "start"])
    args = p.parse_args()
    iid = get("DummyInstanceId")
    if iid == "none":
        raise SystemExit("ダミー EC2 はありません（createDummyInstance=false）。")
    inst = describe(iid)
    if not is_owned(tags_to_dict(inst.get("Tags"))):
        raise SystemExit("教材のタグがありません。安全のため中止します。")
    if args.command == "stop":
        ec2.stop_instances(InstanceIds=[iid])
        print(f"{iid} を止めています（1〜2 分）")
    elif args.command == "start":
        ec2.start_instances(InstanceIds=[iid])
        print(f"{iid} を起動しています（1〜2 分）")
    inst = describe(iid)
    groups = ", ".join(f"{g['GroupName']}({g['GroupId']})" for g in inst.get("SecurityGroups", []))
    print(f"状態: {inst['State']['Name']}  種類: {inst['InstanceType']}  パブリック IP: {inst.get('PublicIpAddress', 'なし')}")
    print(f"セキュリティグループ: {groups}")


if __name__ == "__main__":
    main()
