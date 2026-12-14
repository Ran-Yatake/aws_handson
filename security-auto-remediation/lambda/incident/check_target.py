"""承認フローの最初：検出結果の対象が「教材のダミー EC2」かどうかを確かめる。

戻り値が、Step Functions の次の状態の入力になる。
"""
import boto3
from botocore.exceptions import ClientError

from shared.common import is_drill, is_owned, log, severity_from_guardduty, tags_to_dict

ec2 = boto3.client("ec2")


def handler(event, context):
    d = event.get("detail", {})
    instance_id = d.get("resource", {}).get("instanceDetails", {}).get("instanceId", "")
    score = float(d.get("severity", 0))
    result = {
        "instanceId": instance_id,
        "findingId": d.get("id", "?"),
        "findingType": d.get("type", "?"),
        "title": d.get("title", ""),
        "severity": score,
        "severityLabel": severity_from_guardduty(score),
        "drill": is_drill(event),
        "sample": bool(d.get("service", {}).get("additionalInfo", {}).get("sample")),
        "owned": False,
        "reason": "",
        "currentGroups": [],
    }
    try:
        res = ec2.describe_instances(InstanceIds=[instance_id])
        inst = [i for r in res["Reservations"] for i in r["Instances"]][0]
        result["currentGroups"] = [g["GroupId"] for g in inst.get("SecurityGroups", [])]
        result["state"] = inst.get("State", {}).get("Name", "?")
        if is_owned(tags_to_dict(inst.get("Tags"))):
            result["owned"] = True
            result["reason"] = "教材のダミー EC2 です"
        else:
            result["reason"] = "教材のタグが付いていないインスタンスのため、隔離の対象にしません"
    except (ClientError, IndexError) as e:
        # GuardDuty のサンプルは、実在しないインスタンス ID（i-99999999 など）を指している
        code = e.response["Error"]["Code"] if isinstance(e, ClientError) else "NotFound"
        result["reason"] = f"インスタンスが見つかりません（{code}）。サンプルの検出結果の可能性があります"
    log("check target", **result)
    return result
