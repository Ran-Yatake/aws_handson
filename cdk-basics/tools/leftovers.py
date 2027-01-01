"""後片付けの確認：この教材で作ったものが残っていないかを調べる。

★ 読むだけです。何も削除しません。削除は、10 章の手順で行います。

使い方:
  python tools/leftovers.py
  python tools/leftovers.py --region ap-northeast-1
"""
import argparse

import boto3

PREFIX = "mikazuki"  # この教材のスタックの名前は、全部 Mikazuki で始まります
TAG = ("Project", "cdk-basics")


def ours(text):
    return PREFIX in (text or "").lower()


def show(title, lines):
    print(f"■ {title}")
    for line in lines:
        print(f"  ★ {line}")
    print()
    return len(lines)


def main():
    parser = argparse.ArgumentParser(description="この教材のリソースの消し残りを調べる（読むだけ）")
    parser.add_argument("--region", default="ap-northeast-1")
    args = parser.parse_args()
    session = boto3.Session(region_name=args.region)
    found = 0
    print(f"■ リージョン: {args.region}\n")

    # 1) CloudFormation のスタック
    stacks, toolkit = [], ""
    for page in session.client("cloudformation").get_paginator("describe_stacks").paginate():
        for stack in page["Stacks"]:
            if stack["StackName"] == "CDKToolkit":
                toolkit = stack["StackStatus"]
            elif ours(stack["StackName"]):
                guard = "  終了保護: あり" if stack.get("EnableTerminationProtection") else ""
                stacks.append(f"{stack['StackName']}  {stack['StackStatus']}{guard}")
    found += show("CloudFormation スタック", stacks)

    # 2) DynamoDB の表と、自動で取られたバックアップ
    dynamodb = session.client("dynamodb")
    tables = []
    for page in dynamodb.get_paginator("list_tables").paginate():
        for name in page["TableNames"]:
            if ours(name):
                guard = dynamodb.describe_table(TableName=name)["Table"].get("DeletionProtectionEnabled")
                tables.append(name + ("  削除保護: あり" if guard else ""))
    found += show("DynamoDB の表（保存量に応じて課金）", tables)
    backups = [
        f"{b['TableName']}  {b['BackupType']}  期限: {b.get('BackupExpiryDateTime', 'なし')}"
        for b in dynamodb.list_backups(BackupType="ALL").get("BackupSummaries", [])
        if ours(b["TableName"])
    ]
    print("■ DynamoDB のバックアップ（SYSTEM は、期限が来ると自動で消えます。数には入れません）")
    for line in backups:
        print(f"  ・ {line}")
    print()

    # 3) S3 のバケット（スタックの名前が、小文字になって入っています）
    buckets = [b["Name"] for b in session.client("s3").list_buckets()["Buckets"] if ours(b["Name"])]
    found += show("S3 のバケット（保存量に応じて課金）", buckets)

    # 4) Lambda の関数
    functions = []
    for page in session.client("lambda").get_paginator("list_functions").paginate():
        functions += [f["FunctionName"] for f in page["Functions"] if ours(f["FunctionName"])]
    found += show("Lambda の関数", functions)

    # 5) HTTP API（名前ではなく、タグで見分けます）
    apis = [
        f"{a['Name']}  {a['ApiId']}"
        for a in session.client("apigatewayv2").get_apis().get("Items", [])
        if a.get("Tags", {}).get(TAG[0]) == TAG[1]
    ]
    found += show("API Gateway の HTTP API", apis)

    # 6) ロググループ（Lambda が自分で作ったものは、スタックを消しても残ることがあります）
    groups = []
    for page in session.client("logs").get_paginator("describe_log_groups").paginate():
        groups += [g["logGroupName"] for g in page["logGroups"] if ours(g["logGroupName"])]
    found += show("CloudWatch Logs のロググループ（保存量に応じて少額の課金）", groups)

    # 7) IAM ロール（課金なし）
    roles = []
    for page in session.client("iam").get_paginator("list_roles").paginate():
        roles += [r["RoleName"] for r in page["Roles"] if ours(r["RoleName"])]
    found += show("IAM ロール（課金なし）", roles)

    # 8) bootstrap で作ったもの（ほかの教材でも使うので、残してよい）
    print("■ 参考：CDK の準備用のスタック（ほかの教材でも使います。残してかまいません）")
    print(f"  CDKToolkit  {toolkit or 'なし'}\n")

    if found:
        print(f"★ {found} 個見つかりました。10 章の手順で削除してください。")
    else:
        print("この教材のリソースは見つかりませんでした。おつかれさまでした。")


if __name__ == "__main__":
    main()
