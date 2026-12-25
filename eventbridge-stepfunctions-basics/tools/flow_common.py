"""approve.py と flow_status.py で共通に使う、Step Functions を読むための小さな部品"""
import json
import sys


def find_state_machine(sfn, name: str) -> str:
    for page in sfn.get_paginator("list_state_machines").paginate():
        for m in page["stateMachines"]:
            if m["name"] == name:
                return m["stateMachineArn"]
    sys.exit(f"ステートマシン {name} が見つかりません（名前とリージョンを確認してください）")


def history(sfn, execution_arn: str) -> list[dict]:
    events = []
    for page in sfn.get_paginator("get_execution_history").paginate(
            executionArn=execution_arn, includeExecutionData=True):
        events.extend(page["events"])
    return events


def execution_input(sfn, execution_arn: str) -> dict:
    try:
        data = json.loads(sfn.describe_execution(executionArn=execution_arn).get("input") or "{}")
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def pending_token(events: list[dict]) -> str | None:
    """承認待ちで止まっていれば、そのタスクトークンを返す。

    実行履歴の TaskScheduled には、SNS に渡したメッセージ（最後の行がトークン）が残っている。
    そのあとに「成功・失敗・時間切れ」のイベントがあれば、もう待っていない。
    """
    token = None
    for e in events:
        d = e.get("taskScheduledEventDetails")
        if d and d.get("resource", "").endswith(".waitForTaskToken"):
            message = json.loads(d["parameters"]).get("Message", "")
            lines = message.strip().splitlines() if isinstance(message, str) else []
            token = lines[-1].strip() if lines else None
        elif token and e["type"] in ("TaskSucceeded", "TaskFailed", "TaskTimedOut", "TaskSubmitFailed", "ExecutionAborted"):
            token = None
    return token
