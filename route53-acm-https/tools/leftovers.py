"""後片付けの確認：この教材で作ったものが残っていないかを調べる。

★ 読むだけです。何も削除しません。削除はコンソール（08 章の手順）か `npx cdk destroy` で行います。

使い方:
  python leftovers.py
  python leftovers.py --domain example.com     （B コースの人：自分のドメインの名前を付ける）
"""
import argparse

import boto3
from botocore.exceptions import BotoCoreError, ClientError

MARKS = ("yamabiko", "route53-acm-https", "route53private", "route53public")
found = 0
errors = 0


def ours(text: str) -> bool:
    t = (text or "").lower()
    return any(m in t for m in MARKS)


def hit(text: str) -> None:
    global found
    found += 1
    print(f"  ★ {text}")


def name_tag(resource: dict) -> str:
    return next((t["Value"] for t in resource.get("Tags", []) if t["Key"] == "Name"), "")


def in_domain(name: str, domain: str) -> bool:
    """name が domain そのものか、その下の名前なら True"""
    n = (name or "").rstrip(".").lower()
    return bool(domain) and (n == domain or n.endswith("." + domain))


def section(title: str, func) -> None:
    """1 つの種類を調べる。権限がないなどで失敗しても、次へ進む"""
    global errors
    print(f"■ {title}")
    try:
        func()
    except (ClientError, BotoCoreError) as e:
        errors += 1
        print(f"  （調べられませんでした：{e}）")
    print()


def main() -> None:
    p = argparse.ArgumentParser(description="この教材のリソースの消し残りを調べる（読むだけ）")
    p.add_argument("--region", default="ap-northeast-1")
    p.add_argument("--domain", default="", help="B コースで使った自分のドメイン（例: example.com）")
    args = p.parse_args()
    domain = args.domain.strip().rstrip(".").lower()
    r53 = boto3.client("route53")
    ec2 = boto3.client("ec2", region_name=args.region)

    def zones():
        for page in r53.get_paginator("list_hosted_zones").paginate():
            for z in page["HostedZones"]:
                comment = z["Config"].get("Comment", "")
                if ours(z["Name"]) or ours(comment) or in_domain(z["Name"], domain):
                    kind = "プライベート" if z["Config"]["PrivateZone"] else "公開"
                    hit(f"{z['Name']}  ({kind}・レコード {z['ResourceRecordSetCount']} 個)  {z['Id'].split('/')[-1]}")

    def checks():
        for page in r53.get_paginator("list_health_checks").paginate():
            for h in page["HealthChecks"]:
                alarm = h["HealthCheckConfig"].get("AlarmIdentifier", {}).get("Name", "")
                fqdn = h["HealthCheckConfig"].get("FullyQualifiedDomainName", "")
                if ours(alarm) or ours(fqdn) or in_domain(fqdn, domain):
                    hit(f"{h['Id']}  {alarm or fqdn}")

    def instances():
        for page in ec2.get_paginator("describe_instances").paginate():
            for r in page["Reservations"]:
                for i in r["Instances"]:
                    if ours(name_tag(i)) and i["State"]["Name"] != "terminated":
                        hit(f"{i['InstanceId']}  {name_tag(i)}  {i['State']['Name']}")

    def vpcs():
        for v in ec2.describe_vpcs()["Vpcs"]:
            if ours(name_tag(v)):
                hit(f"{v['VpcId']}  {name_tag(v)}")

    def alarms():
        cw = boto3.client("cloudwatch", region_name=args.region)
        for page in cw.get_paginator("describe_alarms").paginate():
            for a in page["MetricAlarms"]:
                if ours(a["AlarmName"]):
                    hit(a["AlarmName"])

    def roles():
        for page in boto3.client("iam").get_paginator("list_roles").paginate():
            for r in page["Roles"]:
                if ours(r["RoleName"]):
                    hit(r["RoleName"])

    def distributions():
        for page in boto3.client("cloudfront").get_paginator("list_distributions").paginate():
            for d in page["DistributionList"].get("Items", []):
                aliases = d["Aliases"].get("Items", [])
                if ours(d["Comment"]) or ours(" ".join(aliases)) or any(in_domain(a, domain) for a in aliases):
                    hit(f"{d['Id']}  {d['DomainName']}  {', '.join(aliases)}  有効={d['Enabled']}")

    def buckets():
        for b in boto3.client("s3").list_buckets()["Buckets"]:
            if ours(b["Name"]):
                hit(b["Name"])

    def certs():
        acm = boto3.client("acm", region_name="us-east-1")
        for page in acm.get_paginator("list_certificates").paginate():
            for c in page["CertificateSummaryList"]:
                if ours(c["DomainName"]) or in_domain(c["DomainName"].removeprefix("*."), domain):
                    hit(f"{c['DomainName']}  {c.get('Status', '')}")

    def stacks():
        for region in dict.fromkeys((args.region, "us-east-1")):
            cfn = boto3.client("cloudformation", region_name=region)
            for page in cfn.get_paginator("describe_stacks").paginate():
                for s in page["Stacks"]:
                    if ours(s["StackName"]):
                        hit(f"{s['StackName']}  {s['StackStatus']}  ({region})")

    section("ホストゾーン（1 つごとに月額の課金）", zones)
    section("Route 53 のヘルスチェック", checks)
    section(f"EC2 インスタンス（{args.region}・時間課金）", instances)
    section(f"VPC（{args.region}）", vpcs)
    section(f"CloudWatch アラーム（{args.region}）", alarms)
    section("IAM ロール（課金なし）", roles)
    section("CloudFront ディストリビューション（B コース）", distributions)
    section("S3 バケット（B コース）", buckets)
    section("ACM の証明書（us-east-1・B コース・課金なし）", certs)
    section("CloudFormation スタック（CDK 版）", stacks)

    # 登録したドメインは「消し残り」には数えず、自動更新の状態だけを知らせる
    print("■ このアカウントで登録しているドメイン（参考）")
    try:
        domains = boto3.client("route53domains", region_name="us-east-1")
        for page in domains.get_paginator("list_domains").paginate():
            for d in page["Domains"]:
                print(f"  ・{d['DomainName']}  自動更新={'オン（期限の前に更新料がかかる）' if d.get('AutoRenew') else 'オフ'}")
    except (ClientError, BotoCoreError) as e:
        print(f"  （調べられませんでした：{e}）")
    print()

    if found:
        print(f"★ {found} 個見つかりました。08 章の手順で確かめてください（使い続けるドメインのホストゾーンは残します）。")
    elif not errors:
        print("この教材のリソースは見つかりませんでした。おつかれさまでした。")
    if errors:
        print(f"※ 調べられなかった種類が {errors} 個あります。認証情報と権限を確かめて、もう一度実行してください。")


if __name__ == "__main__":
    main()
