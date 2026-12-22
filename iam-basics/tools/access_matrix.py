"""IAM ポリシーシミュレーターの API で「だれが・どのフォルダに・何をできるか」を表にする（読むだけ）。

使い方:
    python access_matrix.py                    # コンソール版（tsubame-*）
    python access_matrix.py --prefix iam-basics  # CDK 版（iam-basics-*）

・ユーザーに付いている ID ベースのポリシー（グループ・バウンダリを含む）だけを評価する。
・バケットポリシー（リソースベースのポリシー）は評価に入れていない（05 章の NOTE）。
・実際に S3 を操作するわけではないので、ファイルは変わらない。
"""
import argparse
import sys

import boto3
from botocore.exceptions import ClientError

USERS = ["hana", "ken", "mio"]  # デザイナー・開発者・経理
FOLDERS = ["design", "dev", "accounting", "shared"]
ACTIONS = ["s3:GetObject", "s3:PutObject"]
MARK = {"allowed": "OK", "implicitDeny": "--", "explicitDeny": "DENY"}


def simulate(iam, user_arn, actions, resources):
    """1 人分をまとめてシミュレーションし、{(action, resource): decision} を返す"""
    result = {}
    paginator = iam.get_paginator("simulate_principal_policy")
    for page in paginator.paginate(
        PolicySourceArn=user_arn, ActionNames=actions, ResourceArns=resources
    ):
        for r in page["EvaluationResults"]:
            result[(r["EvalActionName"], r["EvalResourceName"])] = r["EvalDecision"]
    return result


def main():
    parser = argparse.ArgumentParser(description="S3 のフォルダごとのアクセスを表にする")
    parser.add_argument("--prefix", default="tsubame", help="ユーザー名・バケット名の頭（tsubame か iam-basics）")
    args = parser.parse_args()

    account_id = boto3.client("sts").get_caller_identity()["Account"]
    iam = boto3.client("iam")
    bucket = f"{args.prefix}-files-{account_id}"
    resources = [f"arn:aws:s3:::{bucket}/{folder}/sample.txt" for folder in FOLDERS]

    print(f"バケット: {bucket}")
    print("OK=許可 / --=暗黙の拒否（どこにも許可がない） / DENY=明示的な拒否\n")
    header = f"{'ユーザー':<20}{'操作':<15}" + "".join(f"{f + '/':<13}" for f in FOLDERS)
    print(header)
    print("-" * len(header))
    for name in USERS:
        user_name = f"{args.prefix}-{name}"
        try:
            user_arn = iam.get_user(UserName=user_name)["User"]["Arn"]
            decisions = simulate(iam, user_arn, ACTIONS, resources)
        except ClientError as e:
            print(f"{user_name:<20}（調べられませんでした: {e.response['Error']['Code']}）")
            continue
        for action in ACTIONS:
            cells = "".join(f"{MARK.get(decisions.get((action, res), ''), '?'):<13}" for res in resources)
            print(f"{user_name:<20}{action:<15}{cells}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
