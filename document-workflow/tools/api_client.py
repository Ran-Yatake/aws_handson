"""経費精算の API と、S3 への直接アップロードを Python から行うための部品。

画面（web/js/apply.js・review.js）と同じ手順を、標準ライブラリ（urllib）だけで行う:
  1. POST /api/claims で申請を作り、署名付き URL（POST ポリシー）を受け取る
  2. そのフォームの値 + ファイルを、S3 に multipart/form-data で POST する
  3. GET /api/claims/{claimId} で、状態が変わるのを待つ（ポーリング）
"""
import json
import mimetypes
import os
import secrets
import time
import urllib.error
import urllib.request
from pathlib import Path

import stack_outputs

FINAL_STATUSES = {"APPROVED", "RETURNED", "FAILED"}
STATUS_JA = {"WAITING_UPLOAD": "アップロード待ち", "PROCESSING": "読み取り・検証中", "PENDING_REVIEW": "確認待ち",
             "DECIDING": "判断を反映中", "APPROVED": "承認", "RETURNED": "差し戻し", "FAILED": "失敗"}
CONTENT_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".pdf": "application/pdf"}


def api_url() -> str:
    return stack_outputs.get("ApiUrl").rstrip("/")


def reviewer_key() -> str:
    # 環境変数 REVIEWER_KEY があればそれを、なければ infra/cdk.json の reviewerKey を使う
    return os.environ.get("REVIEWER_KEY") or str(stack_outputs.context("reviewerKey", "") or "")


def call(method: str, path: str, body: dict | None = None, reviewer: bool = False) -> tuple[int, dict]:
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    req = urllib.request.Request(api_url() + path, data=data, method=method)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    if reviewer and reviewer_key():
        req.add_header("x-reviewer-key", reviewer_key())
    try:
        with urllib.request.urlopen(req, timeout=20) as res:
            return res.status, json.loads(res.read() or b"{}")
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return e.code, json.loads(raw)
        except json.JSONDecodeError:
            return e.code, {"raw": raw.decode("utf-8", "replace")}


def build_form(fields: dict, data: bytes, filename: str) -> tuple[bytes, str]:
    """multipart/form-data の本文を作る。S3 の決まりで、file は必ず最後のフィールドにする。"""
    boundary = "----docflow" + secrets.token_hex(8)
    parts = []
    for name, value in fields.items():
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode("utf-8"))
    content_type = fields.get("Content-Type", "application/octet-stream")
    parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{filename}"\r\n'
                 f"Content-Type: {content_type}\r\n\r\n".encode("utf-8"))
    parts.append(data)
    parts.append(f"\r\n--{boundary}--\r\n".encode("utf-8"))
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def post_to_s3(upload: dict, data: bytes, filename: str) -> tuple[int, str]:
    body, content_type = build_form(upload["fields"], data, filename)
    req = urllib.request.Request(upload["url"], data=body, method="POST")
    req.add_header("Content-Type", content_type)
    try:
        with urllib.request.urlopen(req, timeout=60) as res:
            return res.status, res.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def get_claim(claim_id: str) -> dict:
    status, body = call("GET", f"/api/claims/{claim_id}")
    if status != 200:
        raise RuntimeError(f"{status} {body.get('message', body)}")
    return body


def print_result(info: dict) -> None:
    f = info.get("fields") or {}
    conf = info.get("confidence") or {}
    total = f.get("total")
    print(f"    書類: {f.get('doc_type')}  発行者: {f.get('vendor')}（{conf.get('vendor', '-')}）  "
          f"日付: {f.get('date')}（{conf.get('date', '-')}）  合計: {total if total is None else f'{total:,}'}（{conf.get('total', '-')}）")
    for i in info.get("issues") or []:
        print(f"    [{i['severity']:6}] {i['code']:18} {i['message']}")


def wait_until_settled(claim_id: str, timeout_sec: int = 180, interval: float = 3.0) -> dict:
    """状態が変わるたびに表示しながら、終わる（または確認待ちになる）まで待つ。"""
    last, started = None, time.time()
    while True:
        info = get_claim(claim_id)
        status = info.get("status")
        if status != last:
            extra = f"（{info.get('decision')}）" if info.get("decision") else ""
            print(f"  {time.time() - started:5.1f} 秒  {status}  {STATUS_JA.get(status, '')}{extra}")
            last = status
        if status in FINAL_STATUSES or status == "PENDING_REVIEW":
            print_result(info)
            if status == "PENDING_REVIEW":
                print("  → 人の確認待ちです。確認画面（review.html）か python review.py list で確認できます。")
            if status == "FAILED":
                print(f"  → 失敗しました: {info.get('errorName')}。Step Functions のコンソールで実行の履歴を見てください。")
            return info
        if time.time() - started > timeout_sec:
            print("  → 時間内に終わりませんでした。Step Functions のコンソールで実行を確認してください。")
            return info
        time.sleep(interval)


def submit_file(path: Path, applicant: str, email: str, category: str, purpose: str, attendees: int = 0,
                pre_approved: bool = False, host_is_manager: bool = False, wait: bool = True) -> str | None:
    content_type = CONTENT_TYPES.get(path.suffix.lower()) or mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    data = path.read_bytes()
    print(f"[1] 申請を作り、署名付き URL をもらう: {path.name}（{len(data):,} バイト, {content_type}）")
    status, body = call("POST", "/api/claims", {
        "applicant": applicant, "email": email, "category": category, "purpose": purpose,
        "attendees": attendees, "preApproved": pre_approved, "hostIsManager": host_is_manager,
        "contentType": content_type, "size": len(data), "fileName": path.name,
    })
    if status != 201:
        print(f"    → API で断られました: {status} {body.get('message', body)}")
        return None
    claim_id = body["claimId"]
    print(f"    claimId={claim_id}  key={body['key']}")
    print("[2] S3 に直接アップロードする（POST ポリシー）")
    s3_status, text = post_to_s3(body["upload"], data, path.name)
    if s3_status not in (200, 201, 204):
        code = text.split("<Code>")[1].split("</Code>")[0] if "<Code>" in text else "?"
        print(f"    → S3 が {s3_status} を返しました（{code}）。アップロードされていません。")
        return claim_id
    print(f"    → {s3_status}（成功）")
    if wait:
        print("[3] 読み取り・検証が終わるのを待つ（ポーリング）")
        wait_until_settled(claim_id)
    return claim_id
