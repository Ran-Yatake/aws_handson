"""後片付けの確認：この教材で作ったものが残っていないかを調べる。

★ 読むだけです。何も削除しません。削除はコンソール（08 章の手順）か `npx cdk destroy` で行います。

使い方:
  python3 leftovers.py
"""
import argparse

import boto3
from botocore.exceptions import ClientError

MARKS = ("mamezo", "ecs-fargate-basics", "ecsfargatebasics")
found = 0


def ours(text: str) -> bool:
    t = (text or "").lower()
    return any(m in t for m in MARKS)


def name_tag(tags) -> str:
    return next((t["Value"] for t in tags or [] if t["Key"] == "Name"), "")


def section(title: str, items) -> None:
    global found
    print(f"■ {title}")
    try:
        for item in items:
            found += 1
            print(f"  ★ {item}")
    except ClientError as e:
        print(f"  （調べられませんでした：{e.response['Error']['Code']}）")
    print()


def pages(client, op: str, key: str, **kwargs):
    for page in client.get_paginator(op).paginate(**kwargs):
        yield from page[key]


def main() -> None:
    p = argparse.ArgumentParser(description="この教材のリソースの消し残りを調べる（読むだけ）")
    p.add_argument("--region", default="ap-northeast-1")
    args = p.parse_args()

    def client(name: str):
        return boto3.client(name, region_name=args.region)

    ecs, elb, ec2 = client("ecs"), client("elbv2"), client("ec2")
    print(f"■ リージョン: {args.region}\n")

    def running_tasks():
        for arn in pages(ecs, "list_clusters", "clusterArns"):
            name = arn.rsplit("/", 1)[-1]
            if ours(name):
                for task in pages(ecs, "list_tasks", "taskArns", cluster=arn):
                    yield f"{name} のタスク {task.rsplit('/', 1)[-1][:8]}"

    def services():
        for arn in pages(ecs, "list_clusters", "clusterArns"):
            if ours(arn):
                for s in pages(ecs, "list_services", "serviceArns", cluster=arn):
                    yield s.rsplit("/", 1)[-1]

    section("動いているタスク（時間課金・パブリック IPv4 も）", running_tasks())
    section("ECS サービス（残っていると、タスクを止めてもまた起動する）", services())
    section("ロードバランサー（時間課金）",
            (b["LoadBalancerName"] for b in pages(elb, "describe_load_balancers", "LoadBalancers")
             if ours(b["LoadBalancerName"])))
    section("ターゲットグループ",
            (t["TargetGroupName"] for t in pages(elb, "describe_target_groups", "TargetGroups")
             if ours(t["TargetGroupName"])))
    section("ECS クラスター",
            (a.rsplit("/", 1)[-1] for a in pages(ecs, "list_clusters", "clusterArns") if ours(a)))
    section("タスク定義（ACTIVE のもの。課金なし）",
            (a.rsplit("/", 1)[-1] for a in pages(ecs, "list_task_definitions", "taskDefinitionArns", status="ACTIVE")
             if ours(a.rsplit("/", 1)[-1])))
    section("ECR リポジトリ（保存量に応じて課金）",
            (r["repositoryName"] for r in pages(client("ecr"), "describe_repositories", "repositories")
             if ours(r["repositoryName"])))
    section("Parameter Store のパラメータ",
            (x["Name"] for x in pages(client("ssm"), "describe_parameters", "Parameters") if ours(x["Name"])))
    section("CloudWatch Logs のロググループ（保存量に応じて少額の課金）",
            (g["logGroupName"] for g in pages(client("logs"), "describe_log_groups", "logGroups")
             if ours(g["logGroupName"])))
    section("CodeBuild プロジェクト（CDK 版）",
            (n for n in pages(client("codebuild"), "list_projects", "projects") if ours(n)))
    section("VPC", (f"{name_tag(v.get('Tags'))} ({v['VpcId']})" for v in pages(ec2, "describe_vpcs", "Vpcs")
                    if ours(name_tag(v.get("Tags")))))
    section("IAM ロール（課金なし）",
            (r["RoleName"] for r in pages(boto3.client("iam"), "list_roles", "Roles") if ours(r["RoleName"])))
    section("CloudFormation スタック（ECS のコンソールが作ったものと、CDK 版）",
            (f"{s['StackName']}  {s['StackStatus']}"
             for s in pages(client("cloudformation"), "describe_stacks", "Stacks") if ours(s["StackName"])))

    if found:
        print(f"★ {found} 個見つかりました。08 章の手順で削除してください。")
    else:
        print("この教材のリソースは見つかりませんでした。おつかれさまでした。")


if __name__ == "__main__":
    main()
