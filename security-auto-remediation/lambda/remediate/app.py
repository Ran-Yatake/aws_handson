"""自動修復の Lambda：AWS Config の違反を受け取り、教材のリソースだけを自動で直す。

安全装置（05 章）
  1. 教材のタグ（Project=security-auto-remediation）が付いたリソースだけを直す。無ければ通知だけ
  2. DRY_RUN=true なら、直さずに「直すはずだったこと」を記録・通知するだけ
  3. 直す前に今の状態を調べ、すでに直っていれば何もしない（冪等性）
  4. 同じイベントを 2 回処理しない（first_time）
  5. 自動で直すのは「直し方が決まっていて、直しても困る人がいない」2 種類だけ。それ以外は通知だけ
"""
import os

import boto3
from botocore.exceptions import ClientError

from shared.common import (dry_run, first_time, is_owned, log, notify, put_audit, tags_to_dict)

RULE_SSH = os.environ.get("RULE_SSH", "security-auto-remediation-restricted-ssh")
RULE_S3_BPA = os.environ.get("RULE_S3_BPA", "security-auto-remediation-s3-bucket-level-public-access")

ec2 = boto3.client("ec2")
s3 = boto3.client("s3")

WORLD_V4, WORLD_V6 = "0.0.0.0/0", "::/0"
SSH = 22


# ---------- セキュリティグループ：0.0.0.0/0（::/0）から 22 番へのルールを消す ----------

def sg_tags(group_id: str) -> dict:
    groups = ec2.describe_security_groups(GroupIds=[group_id])["SecurityGroups"]
    return tags_to_dict(groups[0].get("Tags")) if groups else {}


def world_ssh_rule_ids(group_id: str) -> list[str]:
    """インターネット全体から 22 番に入れる「受信」ルールの ID を探す。"""
    rules = ec2.describe_security_group_rules(
        Filters=[{"Name": "group-id", "Values": [group_id]}])["SecurityGroupRules"]
    found = []
    for r in rules:
        if r.get("IsEgress"):
            continue
        if r.get("CidrIpv4") != WORLD_V4 and r.get("CidrIpv6") != WORLD_V6:
            continue
        proto = r.get("IpProtocol")
        lo, hi = r.get("FromPort", -1), r.get("ToPort", -1)
        if proto == "-1" or (proto == "tcp" and lo <= SSH <= hi):
            found.append(r["SecurityGroupRuleId"])
    return found


def fix_security_group(group_id: str) -> tuple[str, str, dict]:
    rule_ids = world_ssh_rule_ids(group_id)
    if not rule_ids:
        return "SKIPPED", "すでに直っていました（0.0.0.0/0 の 22 番のルールなし）", {}
    if dry_run():
        return "DRY_RUN", f"DRY_RUN のため、ルール {len(rule_ids)} 個を消しませんでした", {"ruleIds": rule_ids}
    ec2.revoke_security_group_ingress(GroupId=group_id, SecurityGroupRuleIds=rule_ids)
    return "AUTO_FIXED", f"0.0.0.0/0 から 22 番へのルール {len(rule_ids)} 個を削除しました", {"ruleIds": rule_ids}


# ---------- S3：バケットのパブリックアクセスブロックを有効にする ----------

FULL_BLOCK = {
    "BlockPublicAcls": True,
    "IgnorePublicAcls": True,
    "BlockPublicPolicy": True,
    "RestrictPublicBuckets": True,
}


def bucket_tags(bucket: str) -> dict:
    try:
        return tags_to_dict(s3.get_bucket_tagging(Bucket=bucket).get("TagSet"))
    except ClientError as e:
        if e.response["Error"]["Code"] in ("NoSuchTagSet", "NoSuchTagSetError"):
            return {}
        raise


def current_block(bucket: str) -> dict:
    try:
        return s3.get_public_access_block(Bucket=bucket)["PublicAccessBlockConfiguration"]
    except ClientError as e:
        if e.response["Error"]["Code"] == "NoSuchPublicAccessBlockConfiguration":
            return {}
        raise


def fix_bucket(bucket: str) -> tuple[str, str, dict]:
    before = current_block(bucket)
    if all(before.get(k) for k in FULL_BLOCK):
        return "SKIPPED", "すでに直っていました（4 つのブロックがすべて有効）", {"before": before}
    if dry_run():
        return "DRY_RUN", "DRY_RUN のため、パブリックアクセスブロックを有効にしませんでした", {"before": before}
    s3.put_public_access_block(Bucket=bucket, PublicAccessBlockConfiguration=FULL_BLOCK)
    return "AUTO_FIXED", "バケットのパブリックアクセスブロックを 4 つとも有効にしました", {"before": before}


# ---------- 振り分け ----------

# ルール名 → （リソースのタグを読む関数, 直す関数）。ここに無いルールは「通知だけ」
FIXERS = {
    RULE_SSH: (sg_tags, fix_security_group),
    RULE_S3_BPA: (bucket_tags, fix_bucket),
}

ACTION_JA = {
    "AUTO_FIXED": "自動で修復しました",
    "DRY_RUN": "DRY_RUN（修復はしていません）",
    "SKIPPED": "すでに直っていたので何もしませんでした",
    "NOTIFY_ONLY": "通知だけ（自動では直しません）",
    "FAILED": "修復に失敗しました",
}


def handler(event, context):
    detail = event.get("detail", {})
    rule = detail.get("configRuleName", "")
    rtype = detail.get("resourceType", "")
    rid = detail.get("resourceId", "")
    compliance = detail.get("newEvaluationResult", {}).get("complianceType")
    log("config event", rule=rule, resourceType=rtype, resourceId=rid, compliance=compliance)

    if compliance != "NON_COMPLIANT":
        return {"skipped": "not NON_COMPLIANT"}
    if not first_time(event.get("id", "")):
        return {"skipped": "duplicate"}

    severity = "HIGH" if rule == RULE_SSH else "MEDIUM"
    detail_out: dict = {"rule": rule, "resourceType": rtype}

    try:
        if rule not in FIXERS:
            action, note = "NOTIFY_ONLY", "このルールの違反は、影響を人が判断してから直します（例：ポリシーを外すと業務が止まるかもしれない）"
        else:
            read_tags, fix = FIXERS[rule]
            tags = read_tags(rid)
            if not is_owned(tags):
                # ★ 安全装置 1：教材のリソースでなければ、絶対に触らない
                action, note = "NOTIFY_ONLY", "教材のタグが付いていないため、自動では直しません"
            else:
                action, note, extra = fix(rid)
                detail_out.update(extra)
    except ClientError as e:
        action, note = "FAILED", f"{e.response['Error']['Code']}: {e.response['Error'].get('Message', '')}"

    put_audit("remediation", action, rid, severity, note, detail=detail_out)
    notify(f"[{action}] config {rule.replace('security-auto-remediation-', '')}: {rid}", [
        f"【{ACTION_JA[action]}】",
        "",
        f"Config のルール: {rule}",
        f"リソース: {rtype} / {rid}",
        f"結果: {note}",
        f"DRY_RUN: {'はい' if dry_run() else 'いいえ'}",
        "",
        "監査ログは tools/audit.py で確認できます。",
    ])
    return {"action": action, "note": note}
