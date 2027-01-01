"""後片付けの確認：この教材で作ったものが残っていないかを調べる。

★ 読むだけです。何も削除しません。消し方は 08 章にあります。
Kubernetes が作った ALB・EBS・ノードは CDK のスタックに入っていないので、ここで必ず確かめます。

使い方:
  python tools/leftovers.py
終了コード：0＝残りなし、1＝残りがある、2＝調べられなかった項目がある
"""
import argparse
import sys

from botocore.exceptions import BotoCoreError, ClientError

from aws_common import connect

CLUSTER = "eks-basics"
OWNED = [{"Name": "tag:eks:eks-cluster-name", "Values": [CLUSTER]}]
PROJECT = [{"Name": "tag:Project", "Values": ["eks-basics"]}]
STACKS = ("EksBasicsClusterStack", "EksBasicsImageStack")
found: list[str] = []
unknown: list[str] = []


def section(title: str, items) -> None:
    """items を最後まで読んで表示する。途中で失敗したら「調べられなかった」に数える"""
    print(f"■ {title}")
    count = 0
    try:
        for item in items():
            count += 1
            found.append(f"{title}：{item}")
            print(f"  ★ {item}")
        if count == 0:
            print("  残りなし")
    except (ClientError, BotoCoreError) as e:
        why = e.response["Error"]["Code"] if isinstance(e, ClientError) else type(e).__name__
        unknown.append(f"{title}（{why}）")
        print(f"  ？ 調べられませんでした（{why}）")
    print()


def pages(client, op: str, key: str, **kwargs):
    for page in client.get_paginator(op).paginate(**kwargs):
        yield from page.get(key, [])


def tags_of(tags) -> dict:
    return {t["Key"]: t["Value"] for t in tags or []}


def main() -> None:
    p = argparse.ArgumentParser(description="この教材のリソースの消し残りを調べる（読むだけ）")
    p.add_argument("--region", default="ap-northeast-1")
    args = p.parse_args()
    session, me = connect(args.region)
    ec2, elb, eks, cfn, logs, ecr, ssm, iam = (
        session.client(n) for n in ("ec2", "elbv2", "eks", "cloudformation", "logs", "ecr", "ssm", "iam"))
    print(f"アカウント {me['Account']} ／ リージョン {args.region} を調べます（読むだけ）\n")

    def clusters():
        for name in pages(eks, "list_clusters", "clusters"):
            if name == CLUSTER:
                yield f"{name} ← 時間課金"

    def nodes():
        # Auto Mode のノードは「マネージドインスタンス」。既定では一覧に出ないので、含めるよう指定する
        for r in pages(ec2, "describe_instances", "Reservations", Filters=OWNED, IncludeManagedResources=True):
            for i in r["Instances"]:
                if i["State"]["Name"] not in ("terminated", "shutting-down"):
                    yield f"{i['InstanceId']}（{i['InstanceType']}・{i['State']['Name']}）← 時間課金"

    def load_balancers():
        lbs = list(pages(elb, "describe_load_balancers", "LoadBalancers"))
        for i in range(0, len(lbs), 20):  # タグは 1 回に 20 個まで聞ける
            part = {lb["LoadBalancerArn"]: lb for lb in lbs[i:i + 20]}
            for d in elb.describe_tags(ResourceArns=list(part))["TagDescriptions"]:
                if tags_of(d["Tags"]).get("eks:eks-cluster-name") == CLUSTER:
                    lb = part[d["ResourceArn"]]
                    yield f"{lb['LoadBalancerName']}（{lb['State']['Code']}）← 時間課金"

    def target_groups():
        groups = [g["TargetGroupArn"] for g in pages(elb, "describe_target_groups", "TargetGroups")]
        for i in range(0, len(groups), 20):
            for d in elb.describe_tags(ResourceArns=groups[i:i + 20])["TagDescriptions"]:
                if tags_of(d["Tags"]).get("eks:eks-cluster-name") == CLUSTER:
                    yield d["ResourceArn"].split("/")[1]

    def volumes():
        for v in pages(ec2, "describe_volumes", "Volumes", Filters=OWNED, IncludeManagedResources=True):
            pvc = tags_of(v.get("Tags")).get("kubernetes.io/created-for/pvc/name", "ノードのディスク")
            yield f"{v['VolumeId']}（{v['Size']} GiB・{v['State']}・{pvc}）← 容量で課金"

    def nat_gateways():
        for n in pages(ec2, "describe_nat_gateways", "NatGateways", Filters=PROJECT):
            if n["State"] not in ("deleted", "deleting"):
                yield f"{n['NatGatewayId']}（{n['State']}）← 時間課金"

    def addresses():
        for a in ec2.describe_addresses(Filters=PROJECT)["Addresses"]:
            yield f"{a['PublicIp']} ← 時間課金"

    def security_groups():
        for g in pages(ec2, "describe_security_groups", "SecurityGroups", Filters=OWNED):
            yield f"{g['GroupId']}（{g['GroupName']}）"

    def vpcs():
        for v in pages(ec2, "describe_vpcs", "Vpcs", Filters=PROJECT):
            yield v["VpcId"]

    def stacks():
        for s in pages(cfn, "describe_stacks", "Stacks"):
            if s["StackName"] in STACKS:
                yield f"{s['StackName']}（{s['StackStatus']}）"

    def repositories():
        for r in pages(ecr, "describe_repositories", "repositories"):
            if r["repositoryName"] == "eks-basics-web":
                yield f"{r['repositoryName']} ← 保存した量で課金"

    def log_groups():
        for prefix in (f"/aws/containerinsights/{CLUSTER}/", f"/aws/eks/{CLUSTER}/"):
            for g in pages(logs, "describe_log_groups", "logGroups", logGroupNamePrefix=prefix):
                yield f"{g['logGroupName']}（保存期間 {g.get('retentionInDays', '無期限')}）"

    def parameters():
        names = [{"Key": "Name", "Option": "BeginsWith", "Values": ["/eks-basics/"]}]
        for q in pages(ssm, "describe_parameters", "Parameters", ParameterFilters=names):
            yield q["Name"]

    def roles():
        for r in pages(iam, "list_roles", "Roles"):
            if r["RoleName"].startswith(("eks-basics-", "EksBasics")):
                yield f"{r['RoleName']}（無料）"

    section("EKS クラスター", clusters)
    section("ノード（EC2 マネージドインスタンス）", nodes)
    section("ロードバランサー（Ingress が作った ALB）", load_balancers)
    section("ターゲットグループ", target_groups)
    section("EBS ボリューム（PVC が作ったもの）", volumes)
    section("NAT ゲートウェイ", nat_gateways)
    section("Elastic IP", addresses)
    section("セキュリティグループ（EKS が作ったもの）", security_groups)
    section("VPC", vpcs)
    section("CloudFormation スタック", stacks)
    section("ECR リポジトリ", repositories)
    section("ロググループ", log_groups)
    section("Parameter Store", parameters)
    section("IAM ロール", roles)

    print("=" * 50)
    print(f"残っているもの：{len(found)} 件")
    for f in found:
        print(f"  ★ {f}")
    print(f"調べられなかったもの：{len(unknown)} 件")
    for u in unknown:
        print(f"  ？ {u}")
    if unknown:
        print("→ 「調べられなかった」は「残っていない」ではありません。権限や boto3 の版を確かめるか、コンソールで見てください。")
        if any("ParamValidationError" in u for u in unknown):
            print("→ ParamValidationError は boto3 が古いときに出ます：pip install -U -r tools/requirements.txt")
    elif not found:
        print("→ すべて片付いています。おつかれさまでした！")
    sys.exit(2 if unknown else 1 if found else 0)


if __name__ == "__main__":
    main()
