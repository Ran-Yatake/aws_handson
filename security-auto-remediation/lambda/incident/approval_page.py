"""承認ページ（Lambda 関数 URL）：メールのリンクから開き、「承認」か「却下」を選ぶ。

- GET  ?id=…  → 内容の確認ページを表示するだけ（何も実行しない）
- POST        → 判断を記録し、Step Functions にタスクトークンで結果を返す

GET で実行しないのは、メールのセキュリティ製品がリンクを自動で開いて（プレビュー）、
人が押していないのに承認されてしまう事故を防ぐため。
"""
import base64
import html
import json
import urllib.parse

import boto3
from botocore.exceptions import ClientError

from shared.common import log, now_iso, table

sfn = boto3.client("stepfunctions")

PAGE = """<!DOCTYPE html>
<html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex"><title>隔離の承認 | ハコニワ書房</title>
<style>
body{{font-family:'Segoe UI','Hiragino Sans','Noto Sans JP',Meiryo,sans-serif;background:#F3F4F6;color:#1F2937;margin:0;padding:24px}}
.card{{max-width:640px;margin:0 auto;background:#fff;border-radius:12px;padding:24px;border:1px solid #D1D5DB}}
h1{{font-size:20px;margin-top:0}} table{{border-collapse:collapse;width:100%;margin:12px 0}}
td{{border-bottom:1px solid #E5E7EB;padding:6px 4px;vertical-align:top}} td:first-child{{color:#6B7280;width:30%}}
input[type=text]{{width:100%;padding:8px;box-sizing:border-box;margin:4px 0 12px}}
button{{padding:10px 20px;border-radius:8px;border:none;font-size:16px;cursor:pointer;margin-right:8px}}
.ok{{background:#DC2626;color:#fff}} .ng{{background:#E5E7EB;color:#1F2937}} .note{{color:#6B7280;font-size:13px}}
</style></head><body><div class="card">{body}</div></body></html>"""


def page(body: str, status: int = 200) -> dict:
    return {"statusCode": status, "headers": {"Content-Type": "text/html; charset=utf-8",
                                               "Cache-Control": "no-store"},
            "body": PAGE.format(body=body)}


def esc(v) -> str:
    return html.escape(str(v if v is not None else ""))


def load(approval_id: str) -> dict | None:
    if not approval_id:
        return None
    return table().get_item(Key={"pk": f"APPROVAL#{approval_id}", "sk": "-"}).get("Item")


def show_form(item: dict, approval_id: str) -> dict:
    drill = "【訓練】" if item.get("drill") else ""
    body = f"""<h1>{drill}EC2 の隔離の承認</h1>
<table>
<tr><td>対象</td><td>{esc(item['instanceId'])}</td></tr>
<tr><td>検出の種類</td><td>{esc(item['findingType'])}</td></tr>
<tr><td>深刻度</td><td>{esc(item['severity'])}</td></tr>
<tr><td>内容</td><td>{esc(item.get('title'))}</td></tr>
<tr><td>依頼の時刻</td><td>{esc(item.get('createdAt'))}</td></tr>
</table>
<p>承認すると、セキュリティグループを <b>隔離用</b>（通信をすべて止める）に付け替えます。インスタンスは止めず、消しません。</p>
<form method="post">
<input type="hidden" name="id" value="{esc(approval_id)}">
<label>あなたの名前（監査ログに残ります）<input type="text" name="approver" maxlength="40"></label>
<label>コメント（判断の理由）<input type="text" name="comment" maxlength="200"></label>
<button class="ok" name="action" value="approve">承認して隔離する</button>
<button class="ng" name="action" value="reject">却下する</button>
</form>
<p class="note">株式会社ハコニワ書房 情報システム担当（教材用のページです）</p>"""
    return page(body)


def decide(params: dict) -> dict:
    approval_id = params.get("id", "")
    action = params.get("action", "")
    item = load(approval_id)
    if not item or action not in ("approve", "reject"):
        return page("<h1>見つかりません</h1><p>リンクが正しくないか、期限が切れています。</p>", 404)
    approved = action == "approve"
    approver = params.get("approver", "")[:40]
    comment = params.get("comment", "")[:200]
    try:
        # ★ PENDING のときだけ書き換える（2 回押しても、2 回目は何もしない）
        table().update_item(
            Key={"pk": f"APPROVAL#{approval_id}", "sk": "-"},
            UpdateExpression="SET #s = :new, decidedAt = :at, approver = :who",
            ConditionExpression="#s = :pending",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={":new": "APPROVED" if approved else "REJECTED", ":pending": "PENDING",
                                       ":at": now_iso(), ":who": approver},
        )
    except ClientError as e:
        if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
            return page(f"<h1>すでに判断済みです</h1><p>状態: {esc(item.get('status'))}</p>")
        raise
    try:
        sfn.send_task_success(taskToken=item["taskToken"], output=json.dumps({
            "approved": approved, "approver": approver, "comment": comment, "decidedAt": now_iso()},
            ensure_ascii=False))
    except ClientError as e:
        code = e.response["Error"]["Code"]
        if code in ("TaskTimedOut", "TaskDoesNotExist", "InvalidToken"):
            return page("<h1>期限切れです</h1><p>承認の期限が過ぎたため、フローはすでに「隔離しない」で終わっています。</p>", 410)
        raise
    log("decision", approvalId=approval_id, approved=approved, approver=approver)
    word = "承認しました。まもなく隔離されます。" if approved else "却下しました。隔離はしません。"
    return page(f"<h1>{word}</h1><p>結果はメールでも届きます。このページは閉じてかまいません。</p>")


def handler(event, context):
    method = event.get("requestContext", {}).get("http", {}).get("method", "GET")
    if method == "POST":
        body = event.get("body") or ""
        if event.get("isBase64Encoded"):
            body = base64.b64decode(body).decode("utf-8")
        params = {k: v[0] for k, v in urllib.parse.parse_qs(body).items()}
        return decide(params)
    qs = event.get("queryStringParameters") or {}
    item = load(qs.get("id", ""))
    if not item:
        return page("<h1>見つかりません</h1><p>リンクが正しくないか、期限が切れています。</p>", 404)
    if item.get("status") != "PENDING":
        return page(f"<h1>すでに判断済みです</h1><p>状態: {esc(item.get('status'))}</p>")
    return show_form(item, qs.get("id", ""))
