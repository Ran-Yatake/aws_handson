"""費用がかかるものが残っていないかを確かめるスクリプト（読み取りだけ。何も削除しない）

使い方:
  python leftovers.py                  # 東京リージョン（ap-northeast-1）を調べる
  python leftovers.py --region us-east-1

調べるもの:
  - NAT ゲートウェイ（時間課金）
  - Elastic IP アドレス（パブリック IPv4 は時間課金）
  - インターフェイス型の VPC エンドポイント（時間課金）
  - EC2 インスタンス（動いている間は時間課金。止めても EBS は課金）
  - この教材の VPC（midorino-vpc / vpc-network-basics-vpc）とフローログ
"""
import argparse
import sys

import boto3
from botocore.exceptions import BotoCoreError, ClientError

VPC_NAMES = {"midorino-vpc", "vpc-network-basics-vpc"}


def name_of(tags: list[dict] | None) -> str:
    for t in tags or []:
        if t.get("Key") == "Name":
            return t.get("Value", "")
    return "-"


def main() -> None:
    parser = argparse.ArgumentParser(description="費用がかかるネットワークのリソースの残りを調べる")
    parser.add_argument("--region", default="ap-northeast-1")
    args = parser.parse_args()
    ec2 = boto3.client("ec2", region_name=args.region)

    found = 0
    print(f"リージョン: {args.region}\n")

    # NAT ゲートウェイ（削除済みのものは除く）
    nats = ec2.describe_nat_gateways(
        Filters=[{"Name": "state", "Values": ["pending", "available", "deleting"]}]
    )["NatGateways"]
    for n in nats:
        found += 1
        print(f"[NAT ゲートウェイ] {n['NatGatewayId']} {name_of(n.get('Tags'))} 状態={n['State']}  ← 時間課金")

    # Elastic IP
    for a in ec2.describe_addresses()["Addresses"]:
        found += 1
        used = a.get("AssociationId") and "関連付けあり" or "どこにも関連付けられていない"
        print(f"[Elastic IP] {a.get('PublicIp')} {name_of(a.get('Tags'))} {used}  ← 時間課金")

    # インターフェイス型のエンドポイント
    eps = ec2.describe_vpc_endpoints(
        Filters=[{"Name": "vpc-endpoint-type", "Values": ["Interface"]}]
    )["VpcEndpoints"]
    for e in eps:
        if e["State"].lower() in ("deleted", "deleting"):
            continue
        found += 1
        print(f"[インターフェイスエンドポイント] {e['VpcEndpointId']} {e['ServiceName']} AZ 数={len(e.get('SubnetIds', []))}  ← 時間課金")

    # EC2 インスタンス（終了済みは除く）
    res = ec2.describe_instances(
        Filters=[{"Name": "instance-state-name", "Values": ["pending", "running", "stopping", "stopped"]}]
    )["Reservations"]
    for r in res:
        for i in r["Instances"]:
            found += 1
            pub = i.get("PublicIpAddress", "-")
            print(f"[EC2] {i['InstanceId']} {name_of(i.get('Tags'))} 状態={i['State']['Name']} パブリック IP={pub}")

    # この教材の VPC とフローログ
    vpcs = ec2.describe_vpcs()["Vpcs"]
    for v in vpcs:
        if name_of(v.get("Tags")) in VPC_NAMES:
            found += 1
            print(f"[VPC] {v['VpcId']} {name_of(v.get('Tags'))} {v['CidrBlock']}（VPC 自体は無料。中身を消してから削除）")
            logs = ec2.describe_flow_logs(Filters=[{"Name": "resource-id", "Values": [v["VpcId"]]}])["FlowLogs"]
            for fl in logs:
                print(f"    [フローログ] {fl['FlowLogId']} → {fl.get('LogDestinationType')} {fl.get('LogGroupName', '')}")

    print()
    if found == 0:
        print("費用がかかりそうなものは見つかりませんでした。")
    else:
        print(f"{found} 件見つかりました。08 章の順番で削除してください（ほかの教材や自分のリソースは消さないこと）。")


if __name__ == "__main__":
    try:
        main()
    except (BotoCoreError, ClientError) as e:
        print(f"AWS への問い合わせに失敗しました: {e}")
        print("02 章の「AWS CLI の設定」を確認してください（aws sts get-caller-identity が成功するか）。")
        sys.exit(1)
