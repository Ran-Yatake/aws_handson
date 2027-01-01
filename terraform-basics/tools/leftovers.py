"""後片付けの確認：この教材で作ったものが残っていないかを調べる。

★ 読むだけです。何も削除しません。削除は、10 章の手順で行います。

使い方:
  python tools/leftovers.py
"""
import argparse
import sys

import boto3
from botocore.exceptions import BotoCoreError, ClientError

PREFIX = "hinata"  # この教材で作るものの名前は、全部 hinata で始まります


def ours(name):
    """名前のどこかの区切りの先頭が hinata なら、この教材のもの（/aws/lambda/hinata-… なども含む）"""
    return any(part.lower().startswith(PREFIX) for part in name.split("/"))


def pages(client, operation, key, **kwargs):
    for page in client.get_paginator(operation).paginate(**kwargs):
        yield from page.get(key, [])


def find_stacks(s):
    return [x["StackName"] for x in pages(s.client("cloudformation"), "describe_stacks", "Stacks") if ours(x["StackName"])]


def find_tables(s):
    client, found = s.client("dynamodb"), []
    for name in pages(client, "list_tables", "TableNames"):
        if ours(name):
            guard = client.describe_table(TableName=name)["Table"].get("DeletionProtectionEnabled")
            found.append(name + ("  削除保護: あり" if guard else ""))
    return found


def find_buckets(s):
    names = [b["Name"] for b in s.client("s3").list_buckets()["Buckets"] if ours(b["Name"])]
    return [n + ("  ← state のバケット。最後に消す" if n.startswith("hinata-tfstate-") else "") for n in names]


def find_functions(s):
    return [x["FunctionName"] for x in pages(s.client("lambda"), "list_functions", "Functions") if ours(x["FunctionName"])]


def find_apis(s):
    return [f"{x['Name']}  {x['ApiId']}" for x in pages(s.client("apigatewayv2"), "get_apis", "Items") if ours(x["Name"])]


def find_logs(s):
    return [x["logGroupName"] for x in pages(s.client("logs"), "describe_log_groups", "logGroups") if ours(x["logGroupName"])]


def find_roles(s):
    return [x["RoleName"] for x in pages(s.client("iam"), "list_roles", "Roles") if ours(x["RoleName"])]


def find_parameters(s):
    filters = [{"Key": "Name", "Option": "BeginsWith", "Values": ["/hinata-lab/"]}]
    return [x["Name"] for x in pages(s.client("ssm"), "describe_parameters", "Parameters", ParameterFilters=filters)]


def find_backups(s):
    backups = s.client("dynamodb").list_backups(BackupType="ALL").get("BackupSummaries", [])
    return [f"{b['TableName']}  {b['BackupType']}  期限: {b.get('BackupExpiryDateTime', 'なし')}" for b in backups if ours(b["TableName"])]


CHECKS = [
    ("CloudFormation のスタック（CDK 版）", find_stacks),
    ("DynamoDB の表（保存量に応じて課金）", find_tables),
    ("S3 のバケット（保存量に応じて課金）", find_buckets),
    ("Lambda の関数", find_functions),
    ("API Gateway の HTTP API", find_apis),
    ("CloudWatch Logs のロググループ（保存量に応じて課金）", find_logs),
    ("IAM ロール（課金なし）", find_roles),
    ("SSM パラメータ（05 章の練習用・課金なし）", find_parameters),
]


def main():
    parser = argparse.ArgumentParser(description="この教材のリソースの消し残りを調べる（読むだけ）")
    parser.add_argument("--region", default="ap-northeast-1")
    args = parser.parse_args()
    try:
        session = boto3.Session(region_name=args.region)
        session.client("sts").get_caller_identity()
    except (BotoCoreError, ClientError) as error:
        sys.exit(f"AWS につなげませんでした。サインイン（aws login など）をやり直してください。\n{error}")

    found, unknown = 0, 0
    print(f"リージョン: {args.region}\n")
    for title, check in CHECKS:
        print(f"■ {title}")
        try:
            lines = check(session)
        except (BotoCoreError, ClientError) as error:
            unknown += 1
            print(f"  ？ 調べられませんでした: {error}\n")
            continue
        found += len(lines)
        for line in lines:
            print(f"  ★ {line}")
        print("" if lines else "  なし\n")

    print("■ 参考：DynamoDB のバックアップ（SYSTEM は、期限が来ると自動で消えます。数には入れません）")
    try:
        for line in find_backups(session) or ["なし"]:
            print(f"  {line}")
    except (BotoCoreError, ClientError) as error:
        unknown += 1
        print(f"  ？ 調べられませんでした: {error}")

    print()
    if found:
        print(f"★ {found} 個見つかりました。10 章の手順で削除してください。")
    if unknown:
        print(f"？ 調べられなかった項目が {unknown} 個あります。権限を確かめるか、コンソールで見てください。")
    if not found and not unknown:
        print("この教材のリソースは見つかりませんでした。おつかれさまでした。")


if __name__ == "__main__":
    main()
