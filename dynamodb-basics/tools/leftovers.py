"""後片付けの確認：この教材で作ったものが残っていないかを調べる。

★ 読むだけです。何も削除しません。削除はコンソール（08 章の手順）か `npx cdk destroy` で行います。

使い方:
  python leftovers.py
"""
import argparse

import boto3

MARKS = ("kotori", "dynamodb-basics", "dynamodbbasics")


def ours(text: str) -> bool:
    t = (text or "").lower()
    return any(m in t for m in MARKS)


def main() -> None:
    p = argparse.ArgumentParser(description="この教材のリソースの消し残りを調べる（読むだけ）")
    p.add_argument("--region", default="ap-northeast-1")
    args = p.parse_args()
    found = 0
    print(f"■ リージョン: {args.region}\n")

    ddb = boto3.client("dynamodb", region_name=args.region)
    print("■ DynamoDB テーブル")
    for page in ddb.get_paginator("list_tables").paginate():
        for name in page["TableNames"]:
            if ours(name):
                found += 1
                t = ddb.describe_table(TableName=name)["Table"]
                mode = t.get("BillingModeSummary", {}).get("BillingMode", "PROVISIONED")
                note = "  ← 時間課金" if mode == "PROVISIONED" else ""
                print(f"  ★ {name}  {t['TableStatus']}  {mode}{note}")
    print()

    print("■ DynamoDB のバックアップ（オンデマンド）")
    system = []
    start = {}
    while True:
        res = ddb.list_backups(BackupType="ALL", **start)
        for b in res.get("BackupSummaries", []):
            if not ours(b["TableName"]):
                continue
            if b["BackupType"] == "SYSTEM":
                system.append(b)
            else:
                found += 1
                print(f"  ★ {b['BackupName']}（{b['TableName']}）")
        if "LastEvaluatedBackupArn" not in res:
            break
        start = {"ExclusiveStartBackupArn": res["LastEvaluatedBackupArn"]}
    for b in system:
        print(f"  （参考）システムバックアップ {b['BackupName']}：追加料金なし。35 日で自動で消える")
    print()

    lam = boto3.client("lambda", region_name=args.region)
    print("■ Lambda 関数とトリガー")
    for page in lam.get_paginator("list_functions").paginate():
        for f in page["Functions"]:
            if ours(f["FunctionName"]):
                found += 1
                print(f"  ★ {f['FunctionName']}")
    for page in lam.get_paginator("list_event_source_mappings").paginate():
        for m in page["EventSourceMappings"]:
            if ours(m.get("EventSourceArn", "")) or ours(m.get("FunctionArn", "")):
                found += 1
                print(f"  ★ トリガー {m['UUID']}  状態={m['State']}")
    print()

    logs = boto3.client("logs", region_name=args.region)
    print("■ CloudWatch Logs のロググループ")
    for prefix in ("/aws/lambda/kotori", "/aws/lambda/dynamodb-basics"):
        for page in logs.get_paginator("describe_log_groups").paginate(logGroupNamePrefix=prefix):
            for g in page["logGroups"]:
                found += 1
                print(f"  ★ {g['logGroupName']}")
    print()

    iam = boto3.client("iam")
    print("■ IAM ロール（課金なし）")
    for page in iam.get_paginator("list_roles").paginate():
        for r in page["Roles"]:
            if ours(r["RoleName"]):
                found += 1
                print(f"  ★ {r['RoleName']}")
    print()

    cfn = boto3.client("cloudformation", region_name=args.region)
    print("■ CloudFormation スタック（CDK 版）")
    try:
        for s in cfn.describe_stacks(StackName="DynamodbBasicsStack")["Stacks"]:
            found += 1
            print(f"  ★ {s['StackName']}  {s['StackStatus']}")
    except cfn.exceptions.ClientError as e:
        if "does not exist" not in str(e):
            raise
    print()

    if found:
        print(f"★ {found} 個見つかりました。08 章の手順で削除してください。")
    else:
        print("この教材のリソースは見つかりませんでした。おつかれさまでした。")


if __name__ == "__main__":
    main()
