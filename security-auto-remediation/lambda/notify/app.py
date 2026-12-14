"""通知の Lambda：危険な操作（CloudTrail）と脅威の検出（GuardDuty）を、深刻度で振り分けて記録・通知する。

- すべて監査ログ（DynamoDB）と CloudWatch Logs に記録する
- 深刻度が NOTIFY_MIN_SEVERITY（既定は MEDIUM）以上のときだけ、メールを送る
- ここでは何も直さない（人が判断する）
"""
import os

from shared.common import (SEVERITY_JA, SEVERITY_ORDER, first_time, is_drill, log, notify, put_audit,
                           severity_from_guardduty)

MIN_SEVERITY = os.environ.get("NOTIFY_MIN_SEVERITY", "MEDIUM")

# 危険な操作の一覧：イベント名 → （深刻度, 何が起きたか, まずやること）
API_RULES = {
    # 監視・記録を止める（攻撃者が足あとを消すときの典型的な操作）
    "StopLogging": ("HIGH", "CloudTrail の記録が止められました", "だれが止めたかを確認し、すぐに記録を再開する"),
    "DeleteTrail": ("HIGH", "CloudTrail の証跡が削除されました", "だれが消したかを確認し、証跡を作り直す"),
    "UpdateTrail": ("MEDIUM", "CloudTrail の証跡の設定が変わりました", "変更が予定どおりかを確認する"),
    "PutEventSelectors": ("MEDIUM", "CloudTrail の記録する範囲が変わりました", "記録が減っていないかを確認する"),
    "StopConfigurationRecorder": ("HIGH", "AWS Config の記録が止められました", "だれが止めたかを確認し、記録を再開する"),
    "DeleteConfigurationRecorder": ("HIGH", "AWS Config のレコーダーが削除されました", "予定された作業かを確認する"),
    "DeleteDeliveryChannel": ("HIGH", "AWS Config の配信チャネルが削除されました", "予定された作業かを確認する"),
    "DeleteDetector": ("HIGH", "GuardDuty が無効にされました", "だれが無効にしたかを確認し、再び有効にする"),
    "UpdateDetector": ("MEDIUM", "GuardDuty の設定が変わりました", "検知が止まっていないかを確認する"),
    "DisableSecurityHub": ("HIGH", "Security Hub が無効にされました", "予定された作業かを確認する"),
    # 鍵・権限
    "CreateAccessKey": ("MEDIUM", "IAM ユーザーのアクセスキーが作られました", "だれが・何のために作ったかを確認する。不要なら無効化"),
    "CreateLoginProfile": ("MEDIUM", "IAM ユーザーにコンソールのパスワードが設定されました", "予定された作業かを確認する"),
    "PutUserPolicy": ("MEDIUM", "IAM ユーザーにポリシーが直接付けられました", "グループかロールで付けるべきでないか確認する"),
    "AttachUserPolicy": ("MEDIUM", "IAM ユーザーにポリシーが直接付けられました", "グループかロールで付けるべきでないか確認する"),
    "CreateUser": ("LOW", "IAM ユーザーが作られました", "予定された作業かを確認する"),
    # 外に開く
    "DeleteBucketPublicAccessBlock": ("MEDIUM", "S3 バケットのパブリックアクセスブロックが外されました",
                                      "公開してよいバケットか確認する（教材のバケットなら自動修復される）"),
    "PutBucketPolicy": ("LOW", "S3 バケットのポリシーが変わりました", "公開の設定が含まれていないか確認する"),
    "PutBucketAcl": ("LOW", "S3 バケットの ACL が変わりました", "公開の設定が含まれていないか確認する"),
}

WORLD = {"0.0.0.0/0", "::/0"}
RISKY_PORTS = {22, 3389}


def classify_sg_ingress(detail: dict) -> tuple[str, str]:
    """AuthorizeSecurityGroupIngress の中身を見て、深刻度を決める。"""
    perms = (detail.get("requestParameters") or {}).get("ipPermissions", {}).get("items", [])
    open_world, risky = False, False
    for p in perms:
        cidrs = [r.get("cidrIp") for r in (p.get("ipRanges") or {}).get("items", [])]
        cidrs += [r.get("cidrIpv6") for r in (p.get("ipv6Ranges") or {}).get("items", [])]
        if WORLD & set(cidrs):
            open_world = True
            lo, hi = p.get("fromPort", -1), p.get("toPort", -1)
            if p.get("ipProtocol") == "-1" or any(lo <= port <= hi for port in RISKY_PORTS):
                risky = True
    if risky:
        return "HIGH", "セキュリティグループで、インターネット全体に SSH / RDP が開かれました"
    if open_world:
        return "MEDIUM", "セキュリティグループで、インターネット全体にポートが開かれました"
    return "LOW", "セキュリティグループに受信のルールが追加されました"


def handle_api_call(event: dict) -> dict:
    detail = event.get("detail", {})
    name = detail.get("eventName", "")
    who = detail.get("userIdentity", {})
    actor = who.get("arn") or who.get("type", "?")
    if event.get("detail-type") == "AWS Console Sign In via CloudTrail":
        severity, what, todo = "HIGH", "ルートユーザーでサインインされました", "本人の操作か確認する。心当たりがなければ、すぐにパスワード変更と MFA の確認"
        resource = "root"
    elif name == "AuthorizeSecurityGroupIngress":
        severity, what = classify_sg_ingress(detail)
        todo = "必要な通信か確認する（教材の SG なら Config 経由で自動修復される）"
        resource = (detail.get("requestParameters") or {}).get("groupId", "?")
    else:
        severity, what, todo = API_RULES.get(name, ("LOW", f"{name} が呼ばれました", "内容を確認する"))
        params = detail.get("requestParameters") or {}
        resource = params.get("userName") or params.get("bucketName") or params.get("name") or "?"
    return {
        "kind": "alert", "severity": severity, "title": what, "todo": todo, "resource": resource,
        "lines": [
            f"操作: {name or 'ConsoleLogin'}（{detail.get('eventSource', '')}）",
            f"だれが: {actor}",
            f"どこから: {detail.get('sourceIPAddress', '?')}",
            f"いつ: {detail.get('eventTime', event.get('time', '?'))}",
            f"リージョン: {detail.get('awsRegion', event.get('region', '?'))}",
        ],
    }


def handle_finding(event: dict) -> dict:
    d = event.get("detail", {})
    score = float(d.get("severity", 0))
    severity = severity_from_guardduty(score)
    res = d.get("resource", {})
    rtype = res.get("resourceType", "?")
    if rtype == "Instance":
        resource = res.get("instanceDetails", {}).get("instanceId", "?")
    elif rtype == "AccessKey":
        resource = res.get("accessKeyDetails", {}).get("userName", "?")
    elif rtype == "S3Bucket":
        resource = ",".join(b.get("name", "?") for b in res.get("s3BucketDetails", [])) or "?"
    else:
        resource = rtype
    sample = bool(d.get("service", {}).get("additionalInfo", {}).get("sample"))
    return {
        "kind": "alert", "severity": severity, "title": d.get("title", d.get("type", "GuardDuty の検出")),
        "todo": "インシデント対応手順書（templates/playbook.md）に沿って、影響の範囲を調べる",
        "resource": resource,
        "lines": [
            f"検出の種類: {d.get('type', '?')}",
            f"深刻度: {score}（{SEVERITY_JA[severity]}）",
            f"対象: {rtype} / {resource}",
            f"説明: {d.get('description', '')[:400]}",
            f"サンプル: {'はい（練習用のサンプル）' if sample else 'いいえ'}",
            f"検出 ID: {d.get('id', '?')}",
        ],
    }


def handler(event, context):
    drill = is_drill(event)
    if not first_time(event.get("id", "")):
        log("duplicate event skipped", id=event.get("id"))
        return {"skipped": "duplicate"}

    if event.get("detail-type") == "GuardDuty Finding":
        info = handle_finding(event)
    else:
        info = handle_api_call(event)

    severity = info["severity"]
    should_mail = SEVERITY_ORDER[severity] >= SEVERITY_ORDER.get(MIN_SEVERITY, 2)
    action = "NOTIFIED" if should_mail else "RECORDED"
    put_audit("alert", action, info["resource"], severity, info["title"], drill=drill,
              detail={"source": event.get("source"), "detailType": event.get("detail-type"), "lines": info["lines"]})

    if should_mail:
        prefix = "[DRILL] " if drill else ""
        notify(f"{prefix}[{severity}] security alert: {info['resource']}"[:99], [
            ("【訓練】" if drill else "") + f"【{SEVERITY_JA[severity]}】{info['title']}",
            "",
            *info["lines"],
            "",
            f"まずやること: {info['todo']}",
            "※ この通知では、自動では何も直していません（人が判断してください）。",
        ])
    return {"severity": severity, "mailed": should_mail}
