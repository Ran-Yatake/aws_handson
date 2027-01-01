"""08 章：この教材で AWS に作ったものが残っていないかを調べる。

★ 読むだけです。何も削除しません。

  python tools/leftovers.py
  python tools/leftovers.py --profile handson
"""
import argparse

import common

PREFIX = "ai-agent-assistant"
RUNTIME = "ai_agent_assistant"


def checks(s):
    """（見出し, 調べる関数, 補足）のリスト。調べる関数は、見つかった名前のリストを返す"""

    def pages(service, operation, key, **kwargs):
        client = s.client(service)
        if client.can_paginate(operation):
            for page in client.get_paginator(operation).paginate(**kwargs):
                yield from page.get(key, [])
        else:
            yield from getattr(client, operation)(**kwargs).get(key, [])

    def log_groups():
        return [g["logGroupName"] for prefix in (f"/aws/lambda/{PREFIX}-", f"/aws/bedrock-agentcore/runtimes/{RUNTIME}")
                for g in pages("logs", "describe_log_groups", "logGroups", logGroupNamePrefix=prefix)]

    return [
        ("CloudFormation のスタック",
         lambda: [f"{x['StackName']}（{x['StackStatus']}）" for x in pages("cloudformation", "list_stacks", "StackSummaries")
                  if x["StackName"] == common.STACK and x["StackStatus"] != "DELETE_COMPLETE"], "infra で npx cdk destroy"),
        ("AgentCore の Runtime",
         lambda: [x["agentRuntimeName"] for x in pages("bedrock-agentcore-control", "list_agent_runtimes", "agentRuntimes")
                  if x["agentRuntimeName"].startswith(RUNTIME)], ""),
        ("Bedrock のガードレール",
         lambda: [x["name"] for x in pages("bedrock", "list_guardrails", "guardrails") if x["name"].startswith(PREFIX)], ""),
        ("DynamoDB の表", lambda: [x for x in pages("dynamodb", "list_tables", "TableNames") if x.startswith(PREFIX)], ""),
        ("Lambda 関数", lambda: [x["FunctionName"] for x in pages("lambda", "list_functions", "Functions")
                              if x["FunctionName"].startswith(PREFIX)], ""),
        ("API Gateway の HTTP API", lambda: [x["Name"] for x in pages("apigatewayv2", "get_apis", "Items")
                                          if x["Name"].startswith(PREFIX)], ""),
        ("Cognito のユーザープール", lambda: [x["Name"] for x in pages("cognito-idp", "list_user_pools", "UserPools", MaxResults=60)
                                     if x["Name"].startswith(PREFIX)], ""),
        ("IAM ロール", lambda: [x["RoleName"] for x in pages("iam", "list_roles", "Roles")
                             if x["RoleName"].startswith((PREFIX, common.STACK))], ""),
        ("CloudWatch Logs のロググループ", log_groups, "Runtime のロググループは、スタックを消しても残ります（08 章）"),
    ]


def main() -> int:
    p = argparse.ArgumentParser(description="消し残りを調べる（読むだけ）")
    p.add_argument("--profile", default=None)
    args = p.parse_args()

    import boto3

    try:
        s = boto3.Session(region_name=common.REGION, profile_name=args.profile)
        s.client("sts").get_caller_identity()
    except Exception as e:
        print("AWS に接続できないので、何も調べていません。「残っていない」という意味ではありません。")
        print(common.explain(e))
        return 2

    print(f"■ リージョン: {common.REGION}（読むだけ）\n")
    found, failed = 0, 0
    for title, check, note in checks(s):
        try:
            names = check()
        except Exception as e:
            failed += 1
            print(f"？ {title}: 調べられませんでした（{type(e).__name__}）")
            continue
        found += len(names)
        print(f"{'★' if names else '－'} {title}: {f'{len(names)} 個 残っています' if names else 'なし'}")
        for n in names:
            print(f"     {n}")
        if names and note:
            print(f"     → {note}")
    print()
    if found:
        print(f"★ 合計 {found} 個 残っています。08 章を見て消してください。")
    if failed:
        print(f"？ {failed} 種類は調べられませんでした。権限を確かめて、もう一度実行してください。")
    if not found and not failed:
        print("何も残っていません。後片付けは完了です。")
    return 1 if found or failed else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except ImportError:
        raise SystemExit("boto3 がありません。python -m pip install -r tools/requirements.txt を実行してください（02 章）。") from None
