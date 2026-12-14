"""隔離：EC2 のセキュリティグループを、隔離用（通信をすべて許可しない）に付け替える。

- 元のセキュリティグループは、インスタンスのタグ PreviousSecurityGroups に残す（元に戻すとき・調査のため）
- すでに隔離済みなら、何もしない（冪等性）
- DRY_RUN なら、付け替えない
"""
import os

import boto3

from shared.common import dry_run, log, now_iso

QUARANTINE_SG_ID = os.environ["QUARANTINE_SG_ID"]
ec2 = boto3.client("ec2")


def handler(event, context):
    instance_id = event["instanceId"]
    res = ec2.describe_instances(InstanceIds=[instance_id])
    inst = [i for r in res["Reservations"] for i in r["Instances"]][0]
    groups = [g["GroupId"] for g in inst.get("SecurityGroups", [])]

    if groups == [QUARANTINE_SG_ID]:
        result = {"changed": False, "dryRun": dry_run(), "previousGroups": groups, "note": "すでに隔離済みでした"}
    elif dry_run():
        result = {"changed": False, "dryRun": True, "previousGroups": groups,
                  "note": f"DRY_RUN のため、{QUARANTINE_SG_ID} に付け替えませんでした"}
    else:
        # 先に元の SG を記録してから付け替える（途中で失敗しても、元が分かるように）
        ec2.create_tags(Resources=[instance_id], Tags=[
            {"Key": "PreviousSecurityGroups", "Value": ",".join(groups)},
            {"Key": "IsolatedAt", "Value": now_iso()},
        ])
        ec2.modify_instance_attribute(InstanceId=instance_id, Groups=[QUARANTINE_SG_ID])
        result = {"changed": True, "dryRun": False, "previousGroups": groups,
                  "note": f"セキュリティグループを {QUARANTINE_SG_ID}（隔離用）に付け替えました"}
    log("isolate", instanceId=instance_id, **result)
    return result
