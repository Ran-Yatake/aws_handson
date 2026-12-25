"""後片付けの確認：この教材で作ったものが残っていないかを調べる。

★ 読むだけです。何も削除しません。削除はコンソール（08 章の手順）か `npx cdk destroy` で行います。
名前（Name タグなど）に akatsuki か vpc-connectivity が付いたものを探します。
名前を付け忘れたものは見つけられないので、VPC のコンソールでも確かめてください。

使い方:
  python leftovers.py
  python leftovers.py --region ap-northeast-1
"""
import argparse

import boto3
from botocore.exceptions import ClientError

MARKS = ("akatsuki", "vpc-connectivity", "vpcconnectivity")
GONE = {"deleted", "deleting", "failed", "rejected", "expired", "terminated", "shutting-down"}


def ours(text: str) -> bool:
    return any(m in (text or "").lower() for m in MARKS)


def tag_text(item: dict) -> str:
    """Name・Project などのタグの値を、つなげて 1 つの文字にする"""
    return " ".join(t["Value"] for t in item.get("Tags", []))


def name_of(item: dict) -> str:
    return next((t["Value"] for t in item.get("Tags", []) if t["Key"] == "Name"), "(名前なし)")


def state_of(item: dict) -> str:
    state = item.get("State") or item.get("Status") or item.get("ServiceState") or ""
    if isinstance(state, dict):
        state = state.get("Name") or state.get("Code") or ""
    return state


def main() -> None:
    p = argparse.ArgumentParser(description="この教材のリソースの消し残りを調べる（読むだけ）")
    p.add_argument("--region", default="ap-northeast-1")
    args = p.parse_args()
    ec2 = boto3.client("ec2", region_name=args.region)
    charged = free = 0

    def pages(operation: str, key: str) -> list[dict]:
        return [x for page in ec2.get_paginator(operation).paginate() for x in page[key]]

    def show(title: str, rows: list[str], hourly: bool) -> None:
        nonlocal charged, free
        print(f"■ {title}")
        for r in rows:
            print(f"  {'★' if hourly else '・'} {r}")
        if hourly:
            charged += len(rows)
        else:
            free += len(rows)

    print(f"■■ リージョン: {args.region}\n\n【時間課金のもの】")
    tgws = [t for t in pages("describe_transit_gateways", "TransitGateways")
            if state_of(t) not in GONE and ours(tag_text(t))]
    tgw_ids = {t["TransitGatewayId"] for t in tgws}
    atts = [a for a in pages("describe_transit_gateway_attachments", "TransitGatewayAttachments")
            if state_of(a) not in GONE and (a["TransitGatewayId"] in tgw_ids or ours(tag_text(a)))]
    show("Transit Gateway アタッチメント（いちばん高い）",
         [f"{a['TransitGatewayAttachmentId']}  {name_of(a)}  {state_of(a)}" for a in atts], True)
    eps = [e for e in pages("describe_vpc_endpoints", "VpcEndpoints")
           if state_of(e).lower() not in GONE and ours(tag_text(e))]
    show("VPC エンドポイント", [f"{e['VpcEndpointId']}  {name_of(e)}  {state_of(e)}" for e in eps], True)
    elb = boto3.client("elbv2", region_name=args.region)
    show("ロードバランサー", [lb["LoadBalancerName"]
                              for page in elb.get_paginator("describe_load_balancers").paginate()
                              for lb in page["LoadBalancers"] if ours(lb["LoadBalancerName"])], True)
    ins = [i for r in pages("describe_instances", "Reservations") for i in r["Instances"]
           if state_of(i) not in GONE and ours(tag_text(i))]
    show("EC2 インスタンス（停止中でも EBS の料金がかかる）",
         [f"{i['InstanceId']}  {name_of(i)}  {state_of(i)}" for i in ins], True)

    print("\n【置いておくだけなら課金されないもの（消し忘れに注意）】")
    show("Transit Gateway 本体", [f"{t['TransitGatewayId']}  {name_of(t)}  {state_of(t)}" for t in tgws], False)
    svcs = [s for s in pages("describe_vpc_endpoint_service_configurations", "ServiceConfigurations")
            if state_of(s).lower() not in GONE and ours(tag_text(s))]
    show("エンドポイントサービス", [f"{s['ServiceId']}  {name_of(s)}" for s in svcs], False)
    show("ターゲットグループ", [t["TargetGroupName"]
                                for page in elb.get_paginator("describe_target_groups").paginate()
                                for t in page["TargetGroups"] if ours(t["TargetGroupName"])], False)
    pcx = [c for c in pages("describe_vpc_peering_connections", "VpcPeeringConnections")
           if state_of(c) not in GONE and ours(tag_text(c))]
    show("VPC ピアリング接続", [f"{c['VpcPeeringConnectionId']}  {name_of(c)}  {state_of(c)}" for c in pcx], False)
    nips = [n for n in pages("describe_network_insights_paths", "NetworkInsightsPaths") if ours(tag_text(n))]
    show("Reachability Analyzer のパス", [f"{n['NetworkInsightsPathId']}  {name_of(n)}" for n in nips], False)
    vpcs = [v for v in pages("describe_vpcs", "Vpcs") if ours(tag_text(v))]
    show("VPC", [f"{v['VpcId']}  {name_of(v)}  {v['CidrBlock']}" for v in vpcs], False)
    igws = [g for g in pages("describe_internet_gateways", "InternetGateways") if ours(tag_text(g))]
    show("インターネットゲートウェイ", [f"{g['InternetGatewayId']}  {name_of(g)}" for g in igws], False)
    roles = [r["RoleName"] for page in boto3.client("iam").get_paginator("list_roles").paginate()
             for r in page["Roles"] if ours(r["RoleName"])]
    show("IAM ロール", roles, False)

    cfn = boto3.client("cloudformation", region_name=args.region)
    try:
        stacks = cfn.describe_stacks(StackName="VpcConnectivityStack")["Stacks"]
    except ClientError as e:
        if "does not exist" not in str(e):
            raise
        stacks = []
    show("CloudFormation スタック（CDK 版）", [f"{s['StackName']}  {s['StackStatus']}" for s in stacks], False)

    print()
    if charged:
        print(f"★ 時間課金のものが {charged} 個残っています。08 章の手順で、すぐに削除してください。")
    if free:
        print(f"・ 課金されないものが {free} 個残っています。もう使わないなら、08 章の手順で削除してください。")
    if not charged and not free:
        print("この教材のリソースは見つかりませんでした。おつかれさまでした。")


if __name__ == "__main__":
    main()
