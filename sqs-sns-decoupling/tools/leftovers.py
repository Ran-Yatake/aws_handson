"""後片付けの確認：この教材で作ったもの（キュー・トピック・購読・Lambda・ロググループ・IAM ロール）が
残っていないかを調べる。

★ 読むだけです。何も削除しません。削除はコンソール（08 章の手順）か `npx cdk destroy` で行います。

使い方:
  python leftovers.py
  python leftovers.py --region ap-northeast-1
"""
import argparse

import boto3

MARKS = ("shioridou", "sqs-sns-decoupling", "sqssnsdecoupling")


def ours(text: str) -> bool:
    t = (text or "").lower()
    return any(m in t for m in MARKS)


def main() -> None:
    p = argparse.ArgumentParser(description="この教材のリソースの消し残りを調べる（読むだけ）")
    p.add_argument("--region", default="ap-northeast-1")
    args = p.parse_args()
    found = 0
    print(f"■ リージョン: {args.region}\n")

    # 1) SQS のキュー
    sqs = boto3.client("sqs", region_name=args.region)
    print("■ SQS キュー")
    for prefix in ("shioridou", "sqs-sns-decoupling"):
        for page in sqs.get_paginator("list_queues").paginate(QueueNamePrefix=prefix):
            for url in page.get("QueueUrls", []):
                found += 1
                print(f"  ★ {url.rsplit('/', 1)[-1]}")
    print()

    # 2) SNS のトピックと購読
    sns = boto3.client("sns", region_name=args.region)
    print("■ SNS トピック")
    for page in sns.get_paginator("list_topics").paginate():
        for t in page["Topics"]:
            if ours(t["TopicArn"].split(":")[-1]):
                found += 1
                print(f"  ★ {t['TopicArn'].split(':')[-1]}")
    print()
    print("■ SNS の購読（トピックを消すと一緒に消えます。確認待ちのメールの購読も含む）")
    for page in sns.get_paginator("list_subscriptions").paginate():
        for s in page["Subscriptions"]:
            if ours(s["TopicArn"].split(":")[-1]):
                found += 1
                endpoint = s["Endpoint"]
                if s["Protocol"] == "email" and "@" in endpoint:
                    endpoint = endpoint[0] + "***@" + endpoint.split("@", 1)[1]  # 画面に全部出さない
                print(f"  ★ {s['TopicArn'].split(':')[-1]} → {s['Protocol']}: {endpoint.split(':')[-1]}"
                      f"  ({'確認待ち' if s['SubscriptionArn'] == 'PendingConfirmation' else '有効'})")
    print()

    # 3) Lambda 関数とイベントソースマッピング（トリガー）
    lam = boto3.client("lambda", region_name=args.region)
    print("■ Lambda 関数（トリガーが残っていると、空のキューへのポーリングが続きます）")
    for page in lam.get_paginator("list_functions").paginate():
        for f in page["Functions"]:
            if ours(f["FunctionName"]):
                found += 1
                print(f"  ★ {f['FunctionName']}  ({f['Runtime']})")
    for page in lam.get_paginator("list_event_source_mappings").paginate():
        for m in page["EventSourceMappings"]:
            if ours(m.get("EventSourceArn", "")) or ours(m.get("FunctionArn", "")):
                found += 1
                print(f"  ★ トリガー: {m['EventSourceArn'].split(':')[-1]} → "
                      f"{m['FunctionArn'].split(':')[-1]}  状態={m['State']}")
    print()

    # 4) CloudWatch Logs のロググループ
    logs = boto3.client("logs", region_name=args.region)
    print("■ CloudWatch Logs のロググループ（保存量に応じて少額の課金）")
    for prefix in ("/aws/lambda/shioridou", "/aws/lambda/sqs-sns-decoupling"):
        for page in logs.get_paginator("describe_log_groups").paginate(logGroupNamePrefix=prefix):
            for g in page["logGroups"]:
                found += 1
                print(f"  ★ {g['logGroupName']}")
    print()

    # 5) IAM ロール（グローバル。課金はないが、やり直すときに名前がぶつかる）
    iam = boto3.client("iam")
    print("■ IAM ロール（課金なし。残っていると、やり直すときに名前がぶつかる）")
    for page in iam.get_paginator("list_roles").paginate():
        for r in page["Roles"]:
            if ours(r["RoleName"]):
                found += 1
                print(f"  ★ {r['RoleName']}")
    print()

    # 6) CloudFormation のスタック（CDK 版）
    cfn = boto3.client("cloudformation", region_name=args.region)
    print("■ CloudFormation スタック（CDK 版）")
    try:
        for s in cfn.describe_stacks(StackName="SqsSnsDecouplingStack")["Stacks"]:
            found += 1
            print(f"  ★ {s['StackName']}  {s['StackStatus']}")
    except cfn.exceptions.ClientError:
        pass
    print()

    if found:
        print(f"★ {found} 個見つかりました。08 章の手順で削除してください。")
    else:
        print("この教材のリソースは見つかりませんでした。おつかれさまでした。")


if __name__ == "__main__":
    main()
