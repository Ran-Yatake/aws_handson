"""後片付けの確認：この教材で作ったもの（費用がかかるもの・名前がぶつかるもの）が残っていないかを調べる。

★ 読むだけです。何も削除しません。削除はコンソール（08 章の手順）で行います。

使い方:
  python leftovers.py                 # 東京リージョン（ap-northeast-1）を調べる
  python leftovers.py --region us-east-1

名前に yunoka / cloudwatch-monitoring を含むもの、または CloudWatch エージェント・Synthetics が
作ったものを表示します。
"""
import argparse

import boto3
from botocore.exceptions import ClientError

MARKS = ("yunoka", "cloudwatch-monitoring")


def is_ours(*texts) -> bool:
    joined = " ".join(t or "" for t in texts).lower()
    return any(m in joined for m in MARKS)


def name_of(tags) -> str:
    for t in tags or []:
        if t.get("Key") == "Name":
            return t.get("Value", "")
    return ""


def section(title: str) -> None:
    print(f"\n■ {title}")


def main() -> None:
    parser = argparse.ArgumentParser(description="教材で作ったものの消し残りを調べる（読むだけ）")
    parser.add_argument("--region", default="ap-northeast-1")
    args = parser.parse_args()
    r = args.region
    found = 0
    print(f"■ リージョン: {r}")

    # 1) EC2 インスタンス（終了済み以外）
    section("EC2 インスタンス（終了済みは除く・動いている間は時間課金）")
    ec2 = boto3.client("ec2", region_name=r)
    filters = [{"Name": "instance-state-name", "Values": ["pending", "running", "stopping", "stopped"]}]
    for page in ec2.get_paginator("describe_instances").paginate(Filters=filters):
        for res in page["Reservations"]:
            for i in res["Instances"]:
                n = name_of(i.get("Tags"))
                if is_ours(n, str(i.get("Tags"))):
                    found += 1
                    print(f"  ★ {i['InstanceId']}  {i['State']['Name']:8}  名前={n}  "
                          f"詳細モニタリング={i.get('Monitoring', {}).get('State', '-')}")

    # 2) CloudWatch アラーム（メトリクスアラーム・複合アラーム）
    section("CloudWatch アラーム（1 つごとに月額の費用）")
    cw = boto3.client("cloudwatch", region_name=r)
    for page in cw.get_paginator("describe_alarms").paginate(AlarmTypes=["MetricAlarm", "CompositeAlarm"]):
        for a in page.get("MetricAlarms", []) + page.get("CompositeAlarms", []):
            if is_ours(a["AlarmName"]):
                found += 1
                print(f"  ★ {a['AlarmName']}  状態={a['StateValue']}")

    # 3) ダッシュボード
    section("CloudWatch ダッシュボード（無料の枠を超えると月額）")
    for page in cw.get_paginator("list_dashboards").paginate():
        for d in page["DashboardEntries"]:
            if is_ours(d["DashboardName"]):
                found += 1
                print(f"  ★ {d['DashboardName']}")

    # 4) ロググループ（保存している量に費用）
    section("CloudWatch Logs のロググループ（保存量に費用）")
    logs = boto3.client("logs", region_name=r)
    for page in logs.get_paginator("describe_log_groups").paginate():
        for g in page["logGroups"]:
            name = g["logGroupName"]
            synthetics = name.startswith("/aws/lambda/cwsyn-")
            if is_ours(name) or synthetics:
                found += 1
                keep = g.get("retentionInDays", "無期限")
                note = "（Synthetics の canary が作ったもの）" if synthetics else ""
                print(f"  ★ {name}  保持期間={keep}  保存量={g.get('storedBytes', 0):,} bytes{note}")

    # 5) Synthetics の canary
    section("Synthetics の canary（実行 1 回ごとに費用）")
    try:
        syn = boto3.client("synthetics", region_name=r)
        for c in syn.describe_canaries().get("Canaries", []):
            found += 1
            print(f"  ★ {c['Name']}  状態={c['Status']['State']}  結果の保存先={c.get('ArtifactS3Location', '-')}")
    except ClientError as e:
        print(f"  （調べられませんでした: {e.response['Error']['Code']}）")

    # 6) S3 バケット（canary の結果の置き場）
    section("S3 バケット（canary の結果の置き場・保存量に費用）")
    s3 = boto3.client("s3", region_name=r)
    for b in s3.list_buckets().get("Buckets", []):
        name = b["Name"]
        if name.startswith("cw-syn-") or is_ours(name):
            found += 1
            print(f"  ★ {name}")

    # 7) SNS トピック
    section("SNS トピック（費用はほぼかからないが、名前がぶつかる）")
    sns = boto3.client("sns", region_name=r)
    for page in sns.get_paginator("list_topics").paginate():
        for t in page["Topics"]:
            if is_ours(t["TopicArn"]):
                found += 1
                print(f"  ★ {t['TopicArn']}")

    # 8) EventBridge のルール
    section("EventBridge のルール（デフォルトのイベントバス）")
    ev = boto3.client("events", region_name=r)
    for page in ev.get_paginator("list_rules").paginate():
        for rule in page["Rules"]:
            if is_ours(rule["Name"]):
                found += 1
                print(f"  ★ {rule['Name']}  状態={rule.get('State')}")

    # 9) SSM パラメータ（エージェントの設定）
    section("SSM パラメータストア（エージェントの設定）")
    ssm = boto3.client("ssm", region_name=r)
    pf = [{"Key": "Name", "Option": "BeginsWith", "Values": ["AmazonCloudWatch-"]}]
    for page in ssm.get_paginator("describe_parameters").paginate(ParameterFilters=pf):
        for p in page["Parameters"]:
            if is_ours(p["Name"]):
                found += 1
                print(f"  ★ {p['Name']}")

    print()
    if found == 0:
        print("教材で作ったものは見つかりませんでした。おつかれさまでした。")
    else:
        print(f"{found} 件見つかりました。08 章の順番で削除してください。")
        print("（canary・cw-syn- のバケットは、ほかの用途で作ったものでないか確かめてから判断してください）")
    print("※ IAM ロールは、IAM のコンソールで yunoka- / cloudwatch-monitoring- / CloudWatchSyntheticsRole- を検索して確かめてください。")


if __name__ == "__main__":
    main()
