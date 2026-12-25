"""タグの付いた EC2 インスタンスを、まとめて停止・開始する Lambda 関数。

EventBridge Scheduler から {"action": "stop"} または {"action": "start"} を受け取る。
{"action": "stop", "dryRun": true} なら、対象を調べるだけで何もしない。
"""
import os

import boto3

TAG_KEY = os.environ.get("TAG_KEY", "AutoStop")
TAG_VALUE = os.environ.get("TAG_VALUE", "true")
# 操作 → 対象にするインスタンスの今の状態
STATE_FOR = {"stop": "running", "start": "stopped"}

ec2 = boto3.client("ec2")


def find_targets(state: str) -> list[str]:
    """タグと状態が合うインスタンスの ID を集める"""
    pages = ec2.get_paginator("describe_instances").paginate(Filters=[
        {"Name": f"tag:{TAG_KEY}", "Values": [TAG_VALUE]},
        {"Name": "instance-state-name", "Values": [state]},
    ])
    ids = []
    for page in pages:
        for reservation in page["Reservations"]:
            for instance in reservation["Instances"]:
                tags = {t["Key"] for t in instance.get("Tags", [])}
                # Auto Scaling の台数は Auto Scaling に任せる（止めても、新しい 1 台が作られてしまう）
                if "aws:autoscaling:groupName" not in tags:
                    ids.append(instance["InstanceId"])
    return ids


def handler(event, context):
    action = event.get("action")
    if action not in STATE_FOR:
        raise ValueError(f'action は "stop" か "start" にしてください: {action!r}')
    dry_run = bool(event.get("dryRun", False))
    ids = find_targets(STATE_FOR[action])
    print(f"action={action} dryRun={dry_run} tag={TAG_KEY}={TAG_VALUE} targets={ids}")
    if ids and not dry_run:
        if action == "stop":
            ec2.stop_instances(InstanceIds=ids)
        else:
            ec2.start_instances(InstanceIds=ids)
    return {"action": action, "dryRun": dry_run, "count": len(ids), "instanceIds": ids}
