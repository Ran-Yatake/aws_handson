"""後片付けの確認：この演習で作ったものが残っていないかを調べる。

★ 読むだけです。何も削除しません。

調べ方は 3 つ:
  1) タグ Project=troubleshooting-drill が付いたもの（東京と、CloudFront などのグローバルなもの）
  2) 名前に nagisa を含むもの（タグの付かないものを見つける）
  3) 置いてあるだけで時間課金になりやすいもの（名前やタグに関係なく、全部を表示する）

使い方:
  python leftovers.py
  python leftovers.py --region ap-northeast-1
"""
import argparse

import boto3
from botocore.exceptions import BotoCoreError, ClientError

MARKS = ("troubleshooting-drill", "nagisa")


def ours(text: str) -> bool:
    return any(m in (text or "").lower() for m in MARKS)


def tail(arn: str) -> str:
    """アカウント ID を画面に出さないように、ARN の後ろだけを使う"""
    parts = arn.split(":", 5)
    return f"{parts[2]}: {parts[-1]}" if len(parts) == 6 else arn


class Finder:
    def __init__(self, region: str):
        self.region, self.found, self.costly, self.skipped = region, 0, 0, 0

    def pages(self, service: str, op: str, key: str, region: str | None = None, **kwargs):
        """一覧を最後まで読む。権限がないなどで読めないときは、飛ばしたことを表示する"""
        try:
            client = boto3.client(service, region_name=region or self.region)
            if client.can_paginate(op):
                for page in client.get_paginator(op).paginate(**kwargs):
                    yield from page.get(key) or []
            else:
                yield from getattr(client, op)(**kwargs).get(key) or []
        except (ClientError, BotoCoreError) as e:
            self.skipped += 1
            print(f"  （{service} の {op} は調べられませんでした: {type(e).__name__}）")

    def show(self, title: str, names) -> None:
        print(f"■ {title}")
        for name in names:
            self.found += 1
            print(f"  ★ {name}")
        print()

    def show_costly(self, title: str, rows) -> None:
        print(f"■ {title}")
        for name in rows:
            self.costly += 1
            print(f"  ＄ {name}{'  ← この演習のもの' if ours(name) else ''}")
        print()


def main() -> None:
    p = argparse.ArgumentParser(description="この演習のリソースの消し残りを調べる（読むだけ）")
    p.add_argument("--region", default="ap-northeast-1")
    region = p.parse_args().region
    f = Finder(region)
    print(f"■ リージョン: {region}\n")

    # 1) タグで探す（CloudFront などのグローバルなものは us-east-1 に出る）
    tag = [{"Key": "Project", "Values": ["troubleshooting-drill"]}]
    for r in dict.fromkeys((region, "us-east-1")):
        f.show(f"タグ Project=troubleshooting-drill が付いたもの（{r}）",
               (tail(x["ResourceARN"]) for x in f.pages("resourcegroupstaggingapi", "get_resources",
                                                         "ResourceTagMappingList", r, TagFilters=tag)))

    # 2) 名前で探す
    f.show("CloudFormation スタック", (
        s["StackName"] for s in f.pages("cloudformation", "describe_stacks", "Stacks") if ours(s["StackName"])))
    f.show("Lambda 関数", (
        x["FunctionName"] for x in f.pages("lambda", "list_functions", "Functions") if ours(x["FunctionName"])))
    f.show("DynamoDB テーブル", (n for n in f.pages("dynamodb", "list_tables", "TableNames") if ours(n)))
    f.show("S3 バケット", (b["Name"] for b in f.pages("s3", "list_buckets", "Buckets") if ours(b["Name"])))
    f.show("CloudWatch Logs のロググループ", (
        g["logGroupName"] for g in f.pages("logs", "describe_log_groups", "logGroups") if ours(g["logGroupName"])))
    f.show("SQS キュー", (
        u.rsplit("/", 1)[-1] for u in f.pages("sqs", "list_queues", "QueueUrls") if ours(u.rsplit("/", 1)[-1])))
    f.show("CloudWatch アラーム", (
        x["AlarmName"] for x in f.pages("cloudwatch", "describe_alarms", "MetricAlarms") if ours(x["AlarmName"])))
    f.show("KMS のエイリアス（キーが残っている印）", (
        x["AliasName"] for x in f.pages("kms", "list_aliases", "Aliases") if ours(x["AliasName"])))
    f.show("IAM ポリシー（課金なし）", (
        x["PolicyName"] for x in f.pages("iam", "list_policies", "Policies", Scope="Local") if ours(x["PolicyName"])))
    f.show("IAM ロール（課金なし）", (
        r["RoleName"] for r in f.pages("iam", "list_roles", "Roles") if ours(r["RoleName"])))

    # 3) 時間課金になりやすいもの（全部を表示）
    print("―― ここからは、この演習のものかどうかに関係なく、時間課金になりやすいものを全部表示します ――\n")

    def named(x: dict, key: str) -> str:
        name = next((t["Value"] for t in x.get("Tags", []) if t["Key"] == "Name"), "")
        return f"{x[key]} {name}".strip()

    f.show_costly("EC2 インスタンス（終了済みを除く）", (
        f"{named(i, 'InstanceId')} {i['State']['Name']}"
        for r in f.pages("ec2", "describe_instances", "Reservations") for i in r["Instances"]
        if i["State"]["Name"] != "terminated"))
    f.show_costly("ロードバランサー", (
        x["LoadBalancerName"] for x in f.pages("elbv2", "describe_load_balancers", "LoadBalancers")))
    f.show_costly("NAT ゲートウェイ", (
        named(x, "NatGatewayId") for x in f.pages("ec2", "describe_nat_gateways", "NatGateways")
        if x["State"] != "deleted"))
    f.show_costly("Elastic IP アドレス", (named(x, "PublicIp") for x in f.pages("ec2", "describe_addresses", "Addresses")))
    f.show_costly("VPC エンドポイント（インターフェイス型）", (
        f"{named(x, 'VpcEndpointId')} {x['ServiceName']}"
        for x in f.pages("ec2", "describe_vpc_endpoints", "VpcEndpoints") if x["VpcEndpointType"] == "Interface"))
    if f.found:
        print(f"★ この演習のものが {f.found} 件見つかりました（同じものが 2 回数えられることがあります）。09 章の手順で削除してください。")
        print("  削除した直後は、タグの一覧にしばらく残ることがあります。時間をおいて、もう一度調べてください。")
    else:
        print("この演習のタグや名前が付いたものは、見つかりませんでした。")
    if f.costly:
        print(f"＄ 時間課金になりやすいものが {f.costly} 件あります。心当たりのないものは、コンソールで確かめてください。")
    if f.skipped:
        print(f"※ {f.skipped} 種類は調べられませんでした。認証情報と権限を確かめてください。")


if __name__ == "__main__":
    main()
