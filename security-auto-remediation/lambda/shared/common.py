"""すべての Lambda で使う共通の部品（監査ログ・通知・タグの確認・重複チェック）。"""
import datetime as dt
import json
import os
import time
import uuid

import boto3
from botocore.exceptions import ClientError

PROJECT = os.environ.get("PROJECT", "security-auto-remediation")
TABLE_NAME = os.environ.get("TABLE_NAME", "")
TOPIC_ARN = os.environ.get("TOPIC_ARN", "")
TAG_KEY = os.environ.get("TAG_KEY", "Project")
TAG_VALUE = os.environ.get("TAG_VALUE", PROJECT)
DRILL_SOURCE = os.environ.get("DRILL_SOURCE", "hakoniwa.security-drill")

# 深刻度の順番（数字が大きいほど深刻）
SEVERITY_ORDER = {"INFO": 0, "LOW": 1, "MEDIUM": 2, "HIGH": 3, "CRITICAL": 4}
SEVERITY_JA = {"INFO": "情報", "LOW": "低", "MEDIUM": "中", "HIGH": "高", "CRITICAL": "重大"}

_dynamodb = None
_sns = None


def table():
    global _dynamodb
    if _dynamodb is None:
        _dynamodb = boto3.resource("dynamodb")
    return _dynamodb.Table(TABLE_NAME)


def _sns_client():
    global _sns
    if _sns is None:
        _sns = boto3.client("sns")
    return _sns


def dry_run() -> bool:
    """DRY_RUN=true なら、修復・隔離をせずに「やるはずだったこと」だけを記録する。"""
    return os.environ.get("DRY_RUN", "false").lower() == "true"


def now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def is_drill(event: dict) -> bool:
    """模擬のイベント（sample_findings.py が送ったもの）かどうか。"""
    return event.get("source") == DRILL_SOURCE


def log(message: str, **fields) -> None:
    """CloudWatch Logs に 1 行 1 JSON で書く（Logs Insights で検索しやすい）。"""
    print(json.dumps({"message": message, **fields}, ensure_ascii=False, default=str))


def severity_from_guardduty(score: float) -> str:
    """GuardDuty の深刻度（数字）を、ラベルに直す。"""
    if score >= 9:
        return "CRITICAL"
    if score >= 7:
        return "HIGH"
    if score >= 4:
        return "MEDIUM"
    return "LOW"


def put_audit(kind: str, action: str, resource: str, severity: str, summary: str,
              drill: bool = False, detail: dict | None = None) -> str:
    """監査ログを 1 件書く。pk=AUDIT、sk=時刻#ID（時刻の順に並ぶ）。"""
    at = now_iso()
    sk = f"{at}#{uuid.uuid4().hex[:8]}"
    item = {
        "pk": "AUDIT",
        "sk": sk,
        "at": at,
        "kind": kind,            # remediation / alert / incident
        "action": action,        # AUTO_FIXED / DRY_RUN / NOTIFY_ONLY / SKIPPED / ISOLATED ...
        "resource": resource,
        "severity": severity,
        "summary": summary,
        "drill": drill,
        "dryRun": dry_run(),
        "detail": json.dumps(detail or {}, ensure_ascii=False, default=str)[:3500],
    }
    table().put_item(Item=item)
    log("audit", **{k: v for k, v in item.items() if k != "detail"})
    return sk


def notify(subject: str, lines: list[str]) -> None:
    """SNS でメールを送る。件名は ASCII だけ・100 文字未満（SNS の決まり）。本文は日本語で OK。"""
    safe_subject = subject.encode("ascii", "ignore").decode()[:99] or "security alert"
    body = "\n".join(lines) + "\n\n-- 株式会社ハコニワ書房 情報システム担当（security-auto-remediation 教材）"
    _sns_client().publish(TopicArn=TOPIC_ARN, Subject=safe_subject, Message=body)


def first_time(event_id: str, ttl_hours: int = 24) -> bool:
    """同じイベントを 2 回処理しないための印（冪等性）。初めてなら True。

    EventBridge は、失敗したときなどに同じイベントを再送することがある。
    DynamoDB の条件付き書き込み（まだ無いときだけ書く）で、2 回目以降を見分ける。
    """
    if not event_id:
        return True
    try:
        table().put_item(
            Item={"pk": f"EVENT#{event_id}", "sk": "-", "expiresAt": int(time.time()) + ttl_hours * 3600},
            ConditionExpression="attribute_not_exists(pk)",
        )
        return True
    except ClientError as e:
        if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
            return False
        raise


def tags_to_dict(tags: list[dict] | None) -> dict:
    return {t.get("Key"): t.get("Value") for t in (tags or [])}


def is_owned(tags: dict) -> bool:
    """教材のリソース（Project=security-auto-remediation のタグ付き）かどうか。"""
    return tags.get(TAG_KEY) == TAG_VALUE
