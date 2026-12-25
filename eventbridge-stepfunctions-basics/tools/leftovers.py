"""後片付けの確認：この教材で作ったものが残っていないかを調べる。

★ 読むだけです。何も削除しません。削除はコンソール（08 章の手順）か `npx cdk destroy` で行います。

使い方:
  python leftovers.py
"""
import argparse

import boto3

MARKS = ("komorebi", "eventbridge-stepfunctions-basics", "eventbridgestepfunctionsbasics")
found = 0


def ours(text: str) -> bool:
    return any(m in (text or "").lower() for m in MARKS)


def hit(text: str) -> None:
    global found
    found += 1
    print(f"  ★ {text}")


def main() -> None:
    p = argparse.ArgumentParser(description="この教材のリソースの消し残りを調べる（読むだけ）")
    p.add_argument("--region", default="ap-northeast-1")
    args = p.parse_args()

    def client(name: str):
        return boto3.client(name, region_name=args.region)

    print(f"■ リージョン: {args.region}\n")

    print("■ EventBridge Scheduler のスケジュール（最重要：残っていると、決まった時刻に動き続けます）")
    sch = client("scheduler")
    for page in sch.get_paginator("list_schedules").paginate():
        for s in page["Schedules"]:
            if ours(s["Name"]) or ours(s.get("Target", {}).get("Arn", "")):
                hit(f"{s['GroupName']}/{s['Name']}  状態={s['State']}")

    print("\n■ EventBridge のイベントバスとルール")
    ev = client("events")
    token = {}
    while True:  # list_event_buses・list_rules にはページネーターがない場合があるので、自分でめくる
        res = ev.list_event_buses(**token)
        for b in res["EventBuses"]:
            if not ours(b["Name"]):
                continue
            hit(f"バス: {b['Name']}")
            rt = {}
            while True:
                rules = ev.list_rules(EventBusName=b["Name"], **rt)
                for r in rules["Rules"]:
                    hit(f"ルール: {b['Name']} / {r['Name']}  状態={r['State']}")
                if "NextToken" not in rules:
                    break
                rt = {"NextToken": rules["NextToken"]}
        if "NextToken" not in res:
            break
        token = {"NextToken": res["NextToken"]}

    print("\n■ Step Functions のステートマシン")
    sfn = client("stepfunctions")
    for page in sfn.get_paginator("list_state_machines").paginate():
        for m in page["stateMachines"]:
            if not ours(m["name"]):
                continue
            running = ""
            if m["type"] == "STANDARD":
                n = len(sfn.list_executions(stateMachineArn=m["stateMachineArn"], statusFilter="RUNNING")["executions"])
                running = f"  実行中（承認待ちを含む）={n}"
            hit(f"{m['name']}  {m['type']}{running}")

    print("\n■ DynamoDB テーブル")
    for page in client("dynamodb").get_paginator("list_tables").paginate():
        for t in page["TableNames"]:
            if ours(t):
                hit(t)

    print("\n■ Lambda 関数")
    for page in client("lambda").get_paginator("list_functions").paginate():
        for f in page["Functions"]:
            if ours(f["FunctionName"]):
                hit(f["FunctionName"])

    print("\n■ SNS トピック（トピックを消すと、購読も一緒に消えます）")
    for page in client("sns").get_paginator("list_topics").paginate():
        for t in page["Topics"]:
            if ours(t["TopicArn"].split(":")[-1]):
                hit(t["TopicArn"].split(":")[-1])

    print("\n■ CloudWatch Logs のロググループ（保存量に応じて少額の課金）")
    for page in client("logs").get_paginator("describe_log_groups").paginate():
        for g in page["logGroups"]:
            if ours(g["logGroupName"]):
                hit(g["logGroupName"])

    print("\n■ IAM ロール（課金なし。残っていると、やり直すときに名前がぶつかる）")
    iam = boto3.client("iam")
    for page in iam.get_paginator("list_roles").paginate():
        for r in page["Roles"]:
            if ours(r["RoleName"]):
                hit(r["RoleName"])

    print("\n■ CloudFormation スタック（CDK 版）")
    cfn = client("cloudformation")
    try:
        for s in cfn.describe_stacks(StackName="EventBridgeStepFunctionsBasicsStack")["Stacks"]:
            hit(f"{s['StackName']}  {s['StackStatus']}")
    except cfn.exceptions.ClientError as e:
        if "does not exist" not in str(e):
            raise

    print("\n■ 参考：どこにも付いていないカスタマー管理ポリシー（ほかの教材のものかもしれないので、確かめてから削除）")
    prefixes = ("Amazon-EventBridge-Scheduler", "Amazon_EventBridge", "AWSLambdaBasicExecutionRole-")
    for page in iam.get_paginator("list_policies").paginate(Scope="Local"):
        for pol in page["Policies"]:
            if pol["AttachmentCount"] == 0 and pol["PolicyName"].startswith(prefixes):
                print(f"  ・ {pol['PolicyName']}")

    print()
    if found:
        print(f"★ {found} 個見つかりました。08 章の手順で削除してください。")
    else:
        print("この教材のリソースは見つかりませんでした。おつかれさまでした。")


if __name__ == "__main__":
    main()
