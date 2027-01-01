"""「承認待ち」を作り、承認されたら実行する。

作るのはエージェント（道具）、実行するのは承認の API です。
この 2 つの間に、モデルは入りません。
"""
import secrets
from datetime import datetime, timedelta, timezone

from . import settings
from .identity import User
from .store import Conflict

JST = timezone(timedelta(hours=9))

ERRORS = {
    "NOT_FOUND": "その番号の承認待ちはありません。",
    "SELF_APPROVAL": "自分の申請は、自分では承認できません。別の総務の担当者に頼んでください。",
    "EXPIRED": "有効期限が切れています。もう一度、エージェントに頼んでください。",
    "REJECTED": "この申請は、すでに却下されています。",
    "FAILED": "この申請は、実行できませんでした。もう一度、エージェントに頼んでください。",
    "FORBIDDEN": "この操作をする権限がありません。",
    "SLOT_TAKEN": "確認を待っている間に、その時間がほかの予約で埋まりました。",
    "RESERVATION_GONE": "その予約は、もうありません。",
    "OUT_OF_STOCK": "確認を待っている間に、在庫が足りなくなりました。",
    "NOT_PENDING": "ほかの操作と重なりました。一覧を見直してください。",
}


class ApprovalError(Exception):
    def __init__(self, code: str):
        super().__init__(ERRORS[code])
        self.code = code


def create(store, user: User, kind: str, params: dict, summary: str, now: datetime, group: str = "") -> dict:
    """承認待ちを 1 件作る。summary は、モデルの文ではなく、コードが値から組み立てた文。"""
    minutes = settings.GROUP_APPROVAL_MINUTES if group else settings.CONFIRM_MINUTES
    created = int(now.timestamp())
    approval = {
        "approvalId": "apv-" + secrets.token_hex(5),
        "kind": kind,
        "params": params,
        "summary": summary,
        "ownerSub": user.sub,
        "ownerName": user.name,
        "approverKey": f"GROUP#{group}" if group else f"USER#{user.sub}",
        "status": "PENDING",
        "createdAt": created,
        "expiresAt": created + minutes * 60,
        "ttl": created + minutes * 60 + 7 * 86400,  # 期限の 7 日後に、表から自動で消す
    }
    store.put_approval(approval)
    return approval


def public(a: dict, now: datetime) -> dict:
    """画面に見せる形にする（sub などの内部の値は出さない）"""
    status = a["status"]
    if status == "PENDING" and a["expiresAt"] <= now.timestamp():
        status = "EXPIRED"
    return {
        "approvalId": a["approvalId"],
        "kind": a["kind"],
        "summary": a["summary"],
        "requestedBy": a.get("ownerName", ""),
        "approver": "総務" if a["approverKey"].startswith("GROUP#") else "本人",
        "status": status,
        "expiresAt": datetime.fromtimestamp(a["expiresAt"], JST).strftime("%Y-%m-%d %H:%M"),
        **({"resultId": a["resultId"]} if a.get("resultId") else {}),
    }


def list_for(store, user: User, now: datetime) -> list:
    return [public(a, now) for a in store.list_approvals(user.approver_keys)]


def load(store, user: User, approval_id: str) -> dict:
    a = store.get_approval(approval_id)
    # 他人あてのものも「ない」と答える（あることを教えない）
    if a is None or a["approverKey"] not in user.approver_keys:
        raise ApprovalError("NOT_FOUND")
    return a


def approve(store, user: User, approval_id: str, now: datetime) -> dict:
    """承認して、実行する。同じ番号で 2 回呼ばれても、変更は 1 回だけ。"""
    a = load(store, user, approval_id)
    if a["status"] == "DONE":
        return {**public(a, now), "alreadyDone": True}
    if a["status"] != "PENDING":
        raise ApprovalError(a["status"])
    if a["expiresAt"] <= now.timestamp():
        raise ApprovalError("EXPIRED")
    if a["approverKey"].startswith("GROUP#") and a["ownerSub"] == user.sub:
        raise ApprovalError("SELF_APPROVAL")

    # 申請したときではなく、「いま」の権限で、もう一度確かめる
    if a["kind"] == "cancel_reservation":
        r = store.get_reservation(a["params"]["reservationId"])
        if r is None:
            store.close_approval(approval_id, "FAILED", user.sub)
            raise ApprovalError("RESERVATION_GONE")
        if r["ownerSub"] != user.sub and not user.is_admin:
            raise ApprovalError("FORBIDDEN")

    # 予約番号は承認の番号から決める。同じ承認から、違う番号の予約が 2 つできることはない
    prefix = {"room_booking": "res-", "equipment_checkout": "loan-", "cancel_reservation": "cancel-"}[a["kind"]]
    result_id = prefix + approval_id.removeprefix("apv-")
    try:
        store.execute(a, result_id, user.sub, int(now.timestamp()))
    except Conflict as e:
        if e.code == "NOT_PENDING":
            latest = store.get_approval(approval_id)
            if latest["status"] == "DONE":  # ほぼ同時に、もう 1 回押されていた
                return {**public(latest, now), "alreadyDone": True}
            raise ApprovalError("NOT_PENDING") from None
        store.close_approval(approval_id, "FAILED", user.sub)
        raise ApprovalError(e.code) from None
    return public({**a, "status": "DONE", "resultId": result_id}, now)


def reject(store, user: User, approval_id: str, now: datetime) -> dict:
    a = load(store, user, approval_id)
    try:
        store.close_approval(approval_id, "REJECTED", user.sub)
    except Conflict:
        raise ApprovalError("NOT_PENDING") from None
    return public({**a, "status": "REJECTED"}, now)
