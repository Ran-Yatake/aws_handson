"""後片付けの確認：この教材で作ったもの（Lambda・API Gateway・DynamoDB・ロググループ・IAM ロール）が残っていないかを調べる。

★ 読むだけです。何も削除しません。削除はコンソール（08 章の手順）と cdk destroy で行います。

使い方:
  python leftovers.py                 # 東京リージョン（ap-northeast-1）を調べる
  python leftovers.py --region us-east-1

名前に sorairo / serverless-api-basics を含むものを表示します。
"""
import argparse

import boto3

MARKS = ("sorairo", "serverless-api-basics", "serverlessapibasics")


def is_ours(text: str) -> bool:
    t = (text or "").lower()
    return any(m in t for m in MARKS)


def main() -> None:
    parser = argparse.ArgumentParser(description="この教材のリソースの消し残りを調べる（読むだけ）")
    parser.add_argument("--region", default="ap-northeast-1")
    args = parser.parse_args()
    found = 0
    print(f"■ リージョン: {args.region}\n")

    # 1) Lambda 関数
    print("■ Lambda 関数")
    lam = boto3.client("lambda", region_name=args.region)
    for page in lam.get_paginator("list_functions").paginate():
        for f in page["Functions"]:
            if is_ours(f["FunctionName"]):
                found += 1
                print(f"  ★ {f['FunctionName']}  {f.get('Runtime', '-')}  メモリ {f.get('MemorySize')} MB")
    print()

    # 2) API Gateway（HTTP API と REST API）
    print("■ API Gateway（HTTP API / REST API）")
    v2 = boto3.client("apigatewayv2", region_name=args.region)
    for page in v2.get_paginator("get_apis").paginate():
        for a in page["Items"]:
            if is_ours(a["Name"]):
                found += 1
                print(f"  ★ {a['Name']}  {a['ProtocolType']}  {a.get('ApiEndpoint', '-')}")
    v1 = boto3.client("apigateway", region_name=args.region)
    for page in v1.get_paginator("get_rest_apis").paginate():
        for a in page["items"]:
            if is_ours(a["name"]):
                found += 1
                print(f"  ★ {a['name']}  REST  id={a['id']}")
    print()

    # 3) DynamoDB テーブル（データの保存の費用がかかる）
    print("■ DynamoDB テーブル")
    ddb = boto3.client("dynamodb", region_name=args.region)
    for page in ddb.get_paginator("list_tables").paginate():
        for name in page["TableNames"]:
            if is_ours(name):
                found += 1
                print(f"  ★ {name}")
    print()

    # 4) CloudWatch Logs のロググループ（関数を消しても残る）
    print("■ CloudWatch Logs のロググループ（Lambda 関数を消しても残る）")
    logs = boto3.client("logs", region_name=args.region)
    for prefix in ("/aws/lambda/sorairo", "/aws/lambda/serverless-api-basics"):
        for page in logs.get_paginator("describe_log_groups").paginate(logGroupNamePrefix=prefix):
            for g in page["logGroups"]:
                found += 1
                size_kb = g.get("storedBytes", 0) / 1024
                print(f"  ★ {g['logGroupName']}  保存 {g.get('retentionInDays', '無期限')} 日  {size_kb:.1f} KB")
    print()

    # 5) IAM ロール（課金はないが、名前がぶつかる・権限が残る）
    print("■ IAM ロール（課金なし。ただし不要な権限は残さない）")
    iam = boto3.client("iam")
    for page in iam.get_paginator("list_roles").paginate():
        for r in page["Roles"]:
            if is_ours(r["RoleName"]):
                found += 1
                print(f"  ★ {r['RoleName']}")
    print()

    if found == 0:
        print("この教材のリソースは見つかりませんでした。おつかれさまでした。")
    else:
        print(f"★ の付いたものが {found} 個残っています。08 章の手順で削除してください。")


if __name__ == "__main__":
    main()
