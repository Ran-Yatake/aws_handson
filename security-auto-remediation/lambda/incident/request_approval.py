"""承認の依頼：承認ページのリンクをメールで送り、Step Functions を「待ち」にする。

Step Functions から受け取ったタスクトークンは、メールには書かず DynamoDB に保存する。
メールのリンクには、ランダムな承認 ID だけを入れる（トークンをメールに流さないため）。
"""
import os
import secrets
import time

from shared.common import SEVERITY_JA, table, log, now_iso, notify, put_audit

APPROVAL_URL = os.environ.get("APPROVAL_URL", "").rstrip("/")
TIMEOUT_MIN = int(os.environ.get("APPROVAL_TIMEOUT_MINUTES", "60"))


def handler(event, context):
    token = event["taskToken"]
    t = event["target"]
    approval_id = secrets.token_urlsafe(16)
    table().put_item(Item={
        "pk": f"APPROVAL#{approval_id}",
        "sk": "-",
        "taskToken": token,
        "status": "PENDING",
        "instanceId": t["instanceId"],
        "findingType": t["findingType"],
        "severity": str(t["severity"]),
        "title": t.get("title", ""),
        "drill": t.get("drill", False),
        "createdAt": now_iso(),
        "expiresAt": int(time.time()) + (TIMEOUT_MIN + 60) * 60,
    })
    link = f"{APPROVAL_URL}/?id={approval_id}"
    put_audit("incident", "APPROVAL_REQUESTED", t["instanceId"], t["severityLabel"],
              f"隔離の承認を依頼しました（{t['findingType']}）", drill=t.get("drill", False),
              detail={"approvalId": approval_id})
    drill = t.get("drill", False)
    notify(f"{'[DRILL] ' if drill else ''}[APPROVAL NEEDED] isolate {t['instanceId']}", [
        ("【訓練】" if drill else "") + f"【{SEVERITY_JA[t['severityLabel']]}】EC2 の隔離の承認をお願いします",
        "",
        f"検出の種類: {t['findingType']}",
        f"内容: {t.get('title', '')}",
        f"対象: {t['instanceId']}（今のセキュリティグループ: {', '.join(t.get('currentGroups', []))}）",
        "",
        "承認すると、このインスタンスのセキュリティグループを「隔離用」（通信をすべて止める）に付け替えます。",
        "インスタンスは止めません・消しません（調査のために残します）。",
        "",
        "下のリンクを開き、内容を確かめてから「承認」か「却下」を押してください。",
        link,
        "",
        f"{TIMEOUT_MIN} 分以内に判断がなければ、隔離せずに終わります。",
    ])
    log("approval requested", approvalId=approval_id, instanceId=t["instanceId"])
    return {"approvalId": approval_id}
