"""経費精算の API（API Gateway の HTTP API から呼ばれる）。

申請者（index.html）
  POST /api/claims                              申請を作り、署名付き URL（POST ポリシー）を返す
  GET  /api/claims/{claimId}                    申請の状態と読み取り結果を返す
確認者（review.html）… ヘッダー x-reviewer-key が必要（cdk.json の reviewerKey を設定した場合）
  GET  /api/review/claims?status=PENDING_REVIEW  状態ごとの一覧
  GET  /api/review/claims/{claimId}             詳細（書類の画像の URL・OCR の行・監査ログ）
  POST /api/review/claims/{claimId}/check       修正した値で、ルールをもう一度チェックする（何も変えない）
  POST /api/review/claims/{claimId}/decision    承認 / 差し戻し（タスクトークンでワークフローを再開する）
GET  /api/health                                動作確認

学習用の簡略化: 申請者の API には認証がなく、確認者の API も「合言葉」だけです（README・06 章の WARNING）。
"""
import base64
import hmac
import json
import os
import re
import secrets
import time
from datetime import datetime, timezone
from decimal import Decimal

import boto3
from boto3.dynamodb.conditions import Key
from botocore.config import Config
from botocore.exceptions import ClientError

import expense_rules as rules  # レイヤー（lambda/common/python）から読み込む

TABLE_NAME = os.environ["TABLE_NAME"]
BUCKET_NAME = os.environ["BUCKET_NAME"]
MAX_UPLOAD_BYTES = int(os.environ.get("MAX_UPLOAD_BYTES", str(3 * 1024 * 1024)))
UPLOAD_URL_EXPIRES = int(os.environ.get("UPLOAD_URL_EXPIRES", "300"))
REVIEWER_KEY = os.environ.get("REVIEWER_KEY", "")
VIEW_URL_EXPIRES = 300

ALLOWED_TYPES = {"image/jpeg": "jpg", "image/png": "png", "application/pdf": "pdf"}
STATUSES = {"WAITING_UPLOAD", "PROCESSING", "PENDING_REVIEW", "DECIDING", "APPROVED", "RETURNED", "FAILED"}
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
CLAIM_ID = re.compile(r"^[0-9]{13}-[0-9a-f]{8}$")

REGION = os.environ.get("AWS_REGION", "ap-northeast-1")
s3 = boto3.client("s3", region_name=REGION, endpoint_url=f"https://s3.{REGION}.amazonaws.com",
                  config=Config(signature_version="s3v4", s3={"addressing_style": "virtual"}))
sfn = boto3.client("stepfunctions")
table = boto3.resource("dynamodb").Table(TABLE_NAME)


class ApiError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status, self.message = status, message


def _default(value):
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    raise TypeError(f"not serializable: {type(value)}")


def response(status: int, body) -> dict:
    return {"statusCode": status,
            "headers": {"Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store"},
            "body": json.dumps(body, ensure_ascii=False, default=_default)}


def parse_body(event) -> dict:
    raw = event.get("body") or ""
    if event.get("isBase64Encoded"):
        raw = base64.b64decode(raw).decode("utf-8")
    try:
        data = json.loads(raw or "{}")
    except json.JSONDecodeError:
        raise ApiError(400, "body must be JSON")
    if not isinstance(data, dict):
        raise ApiError(400, "body must be a JSON object")
    return data


def text(data: dict, key: str, max_len: int, required: bool = True) -> str:
    value = str(data.get(key) or "").strip()
    if required and not value:
        raise ApiError(400, f"{key} is required")
    if len(value) > max_len:
        raise ApiError(400, f"{key} must be {max_len} characters or less")
    return value


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def audit(claim_id: str, actor: str, action: str, detail: dict) -> None:
    at = now_iso()
    table.put_item(Item={"pk": f"CLAIM#{claim_id}", "sk": f"AUDIT#{at}#{secrets.token_hex(2)}",
                         "at": at, "actor": actor, "action": action,
                         "detail": json.dumps(detail, ensure_ascii=False)[:4000]})


def load_meta(claim_id: str) -> dict:
    if not CLAIM_ID.match(claim_id or ""):
        raise ApiError(400, "invalid claimId")
    item = table.get_item(Key={"pk": f"CLAIM#{claim_id}", "sk": "META"}).get("Item")
    if not item:
        raise ApiError(404, "claim not found")
    return item


def loads(item: dict, key: str, default):
    try:
        return json.loads(item.get(key) or "null") or default
    except json.JSONDecodeError:
        return default


def require_reviewer(event) -> None:
    """確認者の合言葉（学習用の簡易的な確認。本番では Cognito などで「だれか」を確かめる）。"""
    if not REVIEWER_KEY:
        return  # cdk.json の reviewerKey が空 = 確認なし（03 章の WARNING）
    given = (event.get("headers") or {}).get("x-reviewer-key", "")
    if not hmac.compare_digest(given.encode("utf-8"), REVIEWER_KEY.encode("utf-8")):
        raise ApiError(401, "reviewer key is missing or wrong")


# ------------------------------------------------------------
# 申請者: POST /api/claims
# ------------------------------------------------------------
def create_claim(event) -> dict:
    data = parse_body(event)
    applicant = text(data, "applicant", 30)
    email = text(data, "email", 100)
    if not EMAIL.match(email):
        raise ApiError(400, "email is invalid")
    category = text(data, "category", 20)
    if category not in rules.CATEGORIES:
        raise ApiError(400, f"category must be one of {sorted(rules.CATEGORIES)}")
    purpose = text(data, "purpose", 200)
    file_name = text(data, "fileName", 100, required=False)  # 元のファイル名（表示と 07 章の比べる処理に使う）
    try:
        attendees = max(0, min(int(data.get("attendees") or 0), 100))
    except (TypeError, ValueError):
        raise ApiError(400, "attendees must be a number")
    content_type = str(data.get("contentType") or "")
    if content_type not in ALLOWED_TYPES:
        raise ApiError(400, f"contentType must be one of {sorted(ALLOWED_TYPES)}")
    size = data.get("size")
    if isinstance(size, int) and size > MAX_UPLOAD_BYTES:
        raise ApiError(400, f"file is too large (max {MAX_UPLOAD_BYTES} bytes)")

    claim_id = f"{int(time.time() * 1000):013d}-{secrets.token_hex(4)}"
    key = f"uploads/{claim_id}.{ALLOWED_TYPES[content_type]}"
    now = now_iso()
    table.put_item(Item={
        "pk": f"CLAIM#{claim_id}", "sk": "META", "claimId": claim_id,
        "status": "WAITING_UPLOAD", "applicant": applicant, "email": email,
        "category": category, "purpose": purpose, "attendees": attendees,
        "preApproved": bool(data.get("preApproved")), "hostIsManager": bool(data.get("hostIsManager")),
        "contentType": content_type, "fileName": file_name, "key": key, "createdAt": now, "updatedAt": now,
        "expiresAt": int(time.time()) + 24 * 3600,  # 1 日アップロードされなければ TTL で消える
    })
    audit(claim_id, applicant, "SUBMITTED", {"category": category, "purpose": purpose, "contentType": content_type})

    post = s3.generate_presigned_post(
        Bucket=BUCKET_NAME, Key=key, Fields={"Content-Type": content_type},
        Conditions=[{"Content-Type": content_type}, ["content-length-range", 1, MAX_UPLOAD_BYTES]],
        ExpiresIn=UPLOAD_URL_EXPIRES,
    )
    return response(201, {"claimId": claim_id, "key": key, "upload": post,
                          "maxBytes": MAX_UPLOAD_BYTES, "expiresIn": UPLOAD_URL_EXPIRES})


PUBLIC_FIELDS = ["claimId", "status", "applicant", "category", "purpose", "attendees", "preApproved",
                 "hostIsManager", "createdAt", "updatedAt", "decision", "decidedBy", "decisionComment",
                 "returnReason", "approvedBy", "extractSource", "errorName", "fileName", "reviewReasons"]


def claim_view(item: dict) -> dict:
    body = {k: item[k] for k in PUBLIC_FIELDS if k in item}
    body["fields"] = loads(item, "fieldsJson", {})
    body["confidence"] = loads(item, "confidenceJson", {}).get("values", {})
    body["issues"] = loads(item, "issuesJson", [])
    return body  # reviewToken（タスクトークン）は秘密の値なので、絶対に返さない


def get_claim(claim_id: str) -> dict:
    return response(200, claim_view(load_meta(claim_id)))


# ------------------------------------------------------------
# 確認者
# ------------------------------------------------------------
def list_claims(event) -> dict:
    status = ((event.get("queryStringParameters") or {}).get("status") or "PENDING_REVIEW").upper()
    if status not in STATUSES:
        raise ApiError(400, f"status must be one of {sorted(STATUSES)}")
    res = table.query(IndexName="byStatus", KeyConditionExpression=Key("status").eq(status),
                      ScanIndexForward=False, Limit=50)
    items = []
    for it in res.get("Items", []):
        v = claim_view(it)
        items.append({k: v.get(k) for k in ("claimId", "status", "applicant", "category", "updatedAt", "decision")}
                     | {"total": v["fields"].get("total"), "vendor": v["fields"].get("vendor"),
                        "issueCount": len([i for i in v["issues"] if i["severity"] != "INFO"])})
    return response(200, {"status": status, "items": items})


def read_json(key: str) -> dict:
    try:
        return json.loads(s3.get_object(Bucket=BUCKET_NAME, Key=key)["Body"].read())
    except ClientError:
        return {}


def review_detail(claim_id: str) -> dict:
    item = load_meta(claim_id)
    body = claim_view(item)
    body["email"] = item.get("email")
    body["contentType"] = item.get("contentType")
    body["confidenceSources"] = loads(item, "confidenceJson", {}).get("sources", {})
    body["hasToken"] = bool(item.get("reviewToken"))
    # 元の書類を、短い時間だけ見られる URL
    body["documentUrl"] = s3.generate_presigned_url(
        "get_object", Params={"Bucket": BUCKET_NAME, "Key": item["key"]}, ExpiresIn=VIEW_URL_EXPIRES)
    tex = read_json(f"extracted/{claim_id}/textract.json")
    bed = read_json(f"extracted/{claim_id}/bedrock.json")
    body["ocr"] = {"lines": tex.get("lines", [])[:300], "avgConfidence": tex.get("avgConfidence"),
                   "elapsedMs": tex.get("elapsedMs"), "fields": tex.get("fields")}
    body["llm"] = {k: bed.get(k) for k in ("modelId", "elapsedMs", "usage", "uncertain", "notes")}
    res = table.query(KeyConditionExpression=Key("pk").eq(f"CLAIM#{claim_id}") & Key("sk").begins_with("AUDIT#"))
    body["audit"] = [{k: a.get(k) for k in ("at", "actor", "action", "detail")} for a in res.get("Items", [])]
    return response(200, body)


def corrected_fields(data: dict, current: dict) -> dict:
    raw = data.get("fields")
    if raw is None:
        return current
    if not isinstance(raw, dict):
        raise ApiError(400, "fields must be an object")
    return rules.normalize_fields(raw)


def check_claim(event, claim_id: str) -> dict:
    """修正した値で、規程のルールだけをもう一度調べる（データは何も変えない）。"""
    item = load_meta(claim_id)
    fields = corrected_fields(parse_body(event), loads(item, "fieldsJson", {}))
    claim = {k: item.get(k) for k in ("category", "purpose", "attendees", "preApproved", "hostIsManager")}
    submitted = datetime.fromisoformat(item["createdAt"]).astimezone(rules.JST).date()
    issues = rules.check(fields, claim, None, submitted)  # 人が確かめた値なので、信頼度は調べない
    return response(200, {"fields": fields, "issues": issues, "decision": rules.decide(issues)})


def decide_claim(event, claim_id: str) -> dict:
    data = parse_body(event)
    decision = str(data.get("decision") or "")
    if decision not in ("approve", "return"):
        raise ApiError(400, "decision must be approve or return")
    reviewer = text(data, "reviewer", 30)
    comment = text(data, "comment", 300, required=False)

    item = load_meta(claim_id)
    token = item.get("reviewToken")
    if item.get("status") != "PENDING_REVIEW" or not token:
        raise ApiError(409, f"this claim is not waiting for review (status={item.get('status')})")

    before = loads(item, "fieldsJson", {})
    fields = corrected_fields(data, before)
    claim = {k: item.get(k) for k in ("category", "purpose", "attendees", "preApproved", "hostIsManager")}
    submitted = datetime.fromisoformat(item["createdAt"]).astimezone(rules.JST).date()
    remaining = [i for i in rules.check(fields, claim, None, submitted) if i["severity"] != "INFO"]
    if decision == "approve" and remaining and not comment:
        raise ApiError(400, "規程に合わない点が残っています。承認する場合は、理由をコメントに書いてください")
    if decision == "return" and not comment:
        raise ApiError(400, "差し戻す場合は、理由をコメントに書いてください")

    changed = {k: {"before": before.get(k), "after": fields.get(k)} for k in fields if before.get(k) != fields.get(k)}
    confidence = loads(item, "confidenceJson", {"values": {}, "sources": {}})
    for k in changed:  # 人が確かめた値は信頼度 100
        confidence.setdefault("values", {})[k] = 100.0
        confidence.setdefault("sources", {})[k] = "human"

    # 先に DynamoDB を「判断中」にする（トークンが同じときだけ = 二重に押されても 1 回だけ通る）
    try:
        table.update_item(
            Key={"pk": f"CLAIM#{claim_id}", "sk": "META"},
            UpdateExpression="SET #s = :deciding, fieldsJson = :f, confidenceJson = :c, decidedBy = :r, "
                             "decisionComment = :cm, reviewIssuesJson = :ri, decidedAt = :now, updatedAt = :now "
                             "REMOVE reviewToken",
            ConditionExpression="#s = :pending AND reviewToken = :tok",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={":deciding": "DECIDING", ":pending": "PENDING_REVIEW", ":tok": token,
                                       ":f": json.dumps(fields, ensure_ascii=False),
                                       ":c": json.dumps(confidence, ensure_ascii=False), ":r": reviewer,
                                       ":cm": comment, ":ri": json.dumps(remaining, ensure_ascii=False),
                                       ":now": now_iso()},
        )
    except ClientError as e:
        if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
            raise ApiError(409, "already decided by someone else")
        raise
    if changed:
        with table.batch_writer() as batch:
            for i, it in enumerate(fields["items"], start=1):
                batch.put_item(Item={"pk": f"CLAIM#{claim_id}", "sk": f"LINE#{i:02d}",
                                     **{k: v for k, v in it.items() if v is not None}})
        audit(claim_id, reviewer, "FIELDS_CORRECTED", {"changes": changed})
    audit(claim_id, reviewer, "REVIEW_DECIDED", {"decision": decision, "comment": comment,
                                                 "remainingIssues": [i["code"] for i in remaining]})

    # ★ タスクトークンを返して、待っているワークフローを再開する
    try:
        sfn.send_task_success(taskToken=token, output=json.dumps(
            {"decision": decision, "reviewer": reviewer, "comment": comment}, ensure_ascii=False))
    except ClientError as e:
        code = e.response["Error"]["Code"]
        audit(claim_id, "api", "RESUME_FAILED", {"error": code})
        if code in ("TaskTimedOut", "InvalidToken", "TaskDoesNotExist"):
            raise ApiError(409, f"the workflow is no longer waiting ({code})")
        raise
    return response(200, {"claimId": claim_id, "decision": decision, "changed": list(changed)})


def handler(event, context):
    route = event.get("routeKey", "")
    claim_id = (event.get("pathParameters") or {}).get("claimId", "")
    try:
        if route == "POST /api/claims":
            return create_claim(event)
        if route == "GET /api/claims/{claimId}":
            return get_claim(claim_id)
        if route == "GET /api/health":
            return response(200, {"ok": True, "time": now_iso(), "reviewerKeyRequired": bool(REVIEWER_KEY)})
        if route.startswith(("GET /api/review", "POST /api/review")):
            require_reviewer(event)
            if route == "GET /api/review/claims":
                return list_claims(event)
            if route == "GET /api/review/claims/{claimId}":
                return review_detail(claim_id)
            if route == "POST /api/review/claims/{claimId}/check":
                return check_claim(event, claim_id)
            if route == "POST /api/review/claims/{claimId}/decision":
                return decide_claim(event, claim_id)
        return response(404, {"message": "not found"})
    except ApiError as e:
        return response(e.status, {"message": e.message})
