"""承認の API。モデルを通らずに、人が直接使う。

  GET  /approvals               自分が承認できるものの一覧
  GET  /approvals/{id}          1 件の内容
  POST /approvals/{id}/approve  承認して、実行する
  POST /approvals/{id}/reject   却下する
"""
import json
import os
from datetime import datetime

from facility import approvals
from facility.identity import user_from_claims
from facility.store import DynamoStore

_store = None
STATUS = {"NOT_FOUND": 404, "SELF_APPROVAL": 403, "FORBIDDEN": 403}  # ほかは 409


def store():
    global _store
    if _store is None:
        _store = DynamoStore(os.environ["DATA_TABLE"], os.environ["APPROVALS_TABLE"])
    return _store


def reply(status: int, body) -> dict:
    return {"statusCode": status, "headers": {"Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store"},
            "body": json.dumps(body, ensure_ascii=False)}


def handler(event, context):
    # トークンの検証は、API Gateway の JWT オーソライザーが済ませている
    user = user_from_claims(event["requestContext"]["authorizer"]["jwt"]["claims"])
    route, now = event["routeKey"], datetime.now(approvals.JST)
    approval_id = (event.get("pathParameters") or {}).get("id", "")
    outcome = "OK"
    try:
        if route == "GET /approvals":
            result = reply(200, {"approvals": approvals.list_for(store(), user, now)})
        elif route == "GET /approvals/{id}":
            result = reply(200, approvals.public(approvals.load(store(), user, approval_id), now))
        elif route == "POST /approvals/{id}/approve":
            result = reply(200, approvals.approve(store(), user, approval_id, now))
        elif route == "POST /approvals/{id}/reject":
            result = reply(200, approvals.reject(store(), user, approval_id, now))
        else:
            result = reply(404, {"error": "NOT_FOUND"})
    except approvals.ApprovalError as e:
        outcome = e.code
        result = reply(STATUS.get(e.code, 409), {"error": e.code, "message": str(e)})
    # だれが・いつ・どの申請を・どうしたか。用件などの中身は書かない
    print(json.dumps({"type": "approval", "route": route, "approvalId": approval_id, "user": user.log_id, "outcome": outcome}))
    return result
