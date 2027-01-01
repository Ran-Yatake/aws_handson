"""後片付けの確認：この教材で AWS に作ったものが残っていないかを調べる。

★ 読むだけです。何も削除しません。削除は 08 章の手順で行います。
GitHub 側（リポジトリや環境）は調べません。

使い方:
  python leftovers.py
  python leftovers.py --region ap-northeast-1 --profile handson
"""
import argparse

import boto3
from botocore.exceptions import ClientError

QUALIFIERS = ("kjstg", "kjprd")
STACKS = ("KujiraShop-", "KujiraGithubFoundation", "CDKToolkit-kjstg", "CDKToolkit-kjprd")
NAMES = ("kujirashop-", "kujira-shop-", "kujira-gha-", "kujira-cfn-exec-", *(f"cdk-{q}-" for q in QUALIFIERS))
OIDC_URL = "token.actions.githubusercontent.com"


def ours(name: str) -> bool:
    return name.lower().startswith(NAMES)


def find(session, region: str):
    """（見出し, 見つかったもののリスト, 補足）を順番に返す"""
    cfn = session.client("cloudformation", region_name=region)
    stacks = [
        f"{s['StackName']}（{s['StackStatus']}）"
        for page in cfn.get_paginator("list_stacks").paginate()
        for s in page["StackSummaries"]
        if s["StackStatus"] != "DELETE_COMPLETE" and s["StackName"].startswith(STACKS)
    ]
    yield "CloudFormation のスタック", stacks, ""

    buckets = [b["Name"] for b in session.client("s3", region_name=region).list_buckets()["Buckets"] if ours(b["Name"])]
    yield "S3 バケット", buckets, "cdk-kj…-assets は、スタックを消しても残ります（08 章）"

    ecr = session.client("ecr", region_name=region)
    repos = [
        r["repositoryName"]
        for page in ecr.get_paginator("describe_repositories").paginate()
        for r in page["repositories"]
        if ours(r["repositoryName"])
    ]
    yield "ECR のリポジトリ", repos, ""

    functions = [
        f["FunctionName"]
        for page in session.client("lambda", region_name=region).get_paginator("list_functions").paginate()
        for f in page["Functions"]
        if ours(f["FunctionName"])
    ]
    yield "Lambda 関数", functions, ""

    logs = session.client("logs", region_name=region)
    groups = [
        g["logGroupName"]
        for prefix in ("/aws/lambda/kujira-shop-", "/aws/lambda/KujiraShop-")
        for page in logs.get_paginator("describe_log_groups").paginate(logGroupNamePrefix=prefix)
        for g in page["logGroups"]
    ]
    yield "CloudWatch Logs のロググループ", groups, ""

    cloudfront = session.client("cloudfront")
    distributions = [
        f"{d['Id']}（{d['Comment']}）"
        for page in cloudfront.get_paginator("list_distributions").paginate()
        for d in page.get("DistributionList", {}).get("Items", [])
        if ours(d.get("Comment", ""))
    ]
    yield "CloudFront のディストリビューション", distributions, ""

    ssm = session.client("ssm", region_name=region)
    names = [f"/cdk-bootstrap/{q}/version" for q in QUALIFIERS]
    yield "Parameter Store のパラメータ", [x["Name"] for x in ssm.get_parameters(Names=names)["Parameters"]], ""

    iam = session.client("iam")
    roles = [r["RoleName"] for page in iam.get_paginator("list_roles").paginate() for r in page["Roles"] if ours(r["RoleName"])]
    yield "IAM ロール", roles, "とくに kujira-gha- は、GitHub から AWS に入る入口です"

    policies = [
        x["PolicyName"]
        for page in iam.get_paginator("list_policies").paginate(Scope="Local")
        for x in page["Policies"]
        if ours(x["PolicyName"])
    ]
    yield "IAM ポリシー", policies, ""

    providers = [
        x["Arn"].split("/", 1)[1]
        for x in iam.list_open_id_connect_providers()["OpenIDConnectProviderList"]
        if x["Arn"].endswith(OIDC_URL)
    ]
    yield "OIDC プロバイダー", providers, "ほかの授業や仕事でも使っているなら、残してください"


def main() -> None:
    p = argparse.ArgumentParser(description="消し残りを調べる（読むだけ）")
    p.add_argument("--region", default="ap-northeast-1")
    p.add_argument("--profile", default=None)
    args = p.parse_args()

    print(f"■ リージョン: {args.region}\n")
    total = 0
    try:
        for title, items, note in find(boto3.Session(profile_name=args.profile), args.region):
            total += len(items)
            print(f"■ {title}: {'なし' if not items else f'{len(items)} 個'}")
            for item in items:
                print(f"  ★ {item}")
            if items and note:
                print(f"     → {note}")
    except ClientError as e:
        raise SystemExit(f"\n途中で止まりました（まだ全部は調べていません）: {e}") from None
    print(f"\n{'★ 合計 ' + str(total) + ' 個 残っています。08 章を見て削除してください。' if total else '何も残っていません。後片付けは完了です。'}")


if __name__ == "__main__":
    main()
