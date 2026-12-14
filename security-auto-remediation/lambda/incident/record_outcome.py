"""承認フローの最後：結果（隔離した・却下・期限切れ・対象外・失敗）を監査ログに記録し、メールで知らせる。"""
import json

from shared.common import SEVERITY_JA, log, notify, put_audit

OUTCOME_JA = {
    "ISOLATED": "承認されたので、隔離しました",
    "DRY_RUN": "承認されましたが、DRY_RUN のため隔離していません",
    "REJECTED": "却下されたので、隔離しませんでした",
    "TIMEOUT": "期限までに判断がなかったので、隔離しませんでした",
    "NOT_OWNED": "教材のリソースではないため、通知だけにしました",
    "FAILED": "処理に失敗しました（ログを確認してください）",
}


def handler(event, context):
    action = event.get("outcome", {}).get("action", "FAILED")
    isolation = event.get("isolation") or {}
    if action == "ISOLATED" and isolation.get("dryRun"):
        action = "DRY_RUN"
    decision = event.get("decision") or {}
    label = event.get("severityLabel", "HIGH")
    instance_id = event.get("instanceId") or "?"
    drill = bool(event.get("drill"))

    lines = [
        ("【訓練】" if drill else "") + f"【{SEVERITY_JA.get(label, label)}】{OUTCOME_JA[action]}",
        "",
        f"検出の種類: {event.get('findingType', '?')}",
        f"対象: {instance_id}",
    ]
    if event.get("reason") and action == "NOT_OWNED":
        lines.append(f"理由: {event['reason']}")
    if decision:
        lines.append(f"判断した人: {decision.get('approver') or '（名前なし）'} ／ コメント: {decision.get('comment') or '-'}")
    if isolation:
        lines.append(f"隔離: {isolation.get('note', '')}")
        lines.append(f"元のセキュリティグループ: {', '.join(isolation.get('previousGroups', []))}")
    if event.get("error"):
        lines.append(f"エラー: {json.dumps(event['error'], ensure_ascii=False)[:500]}")
    if action == "ISOLATED":
        lines += ["", "次は templates/playbook.md の「封じ込めのあと」に進んでください（調査・根本原因・復旧）。"]

    put_audit("incident", action, instance_id, label, OUTCOME_JA[action], drill=drill,
              detail={"decision": decision, "isolation": isolation, "findingId": event.get("findingId")})
    notify(f"{'[DRILL] ' if drill else ''}[{action}] incident flow: {instance_id}", lines)
    log("outcome", action=action, instanceId=instance_id)
    return {"action": action}
