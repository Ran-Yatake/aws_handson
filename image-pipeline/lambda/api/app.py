"""ギャラリーの API（API Gateway の HTTP API から呼ばれる）。

POST /api/uploads          署名付き URL（POST ポリシー）を発行し、「アップロード待ち」の項目を作る
GET  /api/images/{imageId} 画像の状態を返す（画面が数秒ごとに呼ぶ = ポーリング）
GET  /api/feed             新着フィード（公開された画像）を返す
GET  /api/health           動作確認

学習用の簡略化: この API には認証がありません（README・04 章の WARNING を参照）。
"""
import base64
import json
import os
import secrets
import time
from datetime import datetime, timezone
from decimal import Decimal

import boto3
from boto3.dynamodb.conditions import Key
from botocore.config import Config

TABLE_NAME = os.environ["TABLE_NAME"]
BUCKET_NAME = os.environ["BUCKET_NAME"]
MAX_UPLOAD_BYTES = int(os.environ.get("MAX_UPLOAD_BYTES", str(5 * 1024 * 1024)))
UPLOAD_URL_EXPIRES = int(os.environ.get("UPLOAD_URL_EXPIRES", "300"))
VIEW_URL_EXPIRES = 600

# 受け付ける画像の種類（Rekognition が読めるのは JPEG と PNG）
ALLOWED_TYPES = {"image/jpeg": "jpg", "image/png": "png"}
# 学習用の「わざと失敗させる」モード（07 章）
TEST_MODES = {"none", "flaky", "crash"}

# 署名付き URL は、署名バージョン 4 で、リージョンのエンドポイント（s3.<リージョン>.amazonaws.com）に向けて作る
REGION = os.environ.get("AWS_REGION", "ap-northeast-1")
s3 = boto3.client(
    "s3",
    region_name=REGION,
    endpoint_url=f"https://s3.{REGION}.amazonaws.com",
    config=Config(signature_version="s3v4", s3={"addressing_style": "virtual"}),
)
table = boto3.resource("dynamodb").Table(TABLE_NAME)


class ApiError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def _default(value):
    # DynamoDB の数値は Decimal で返ってくるので、JSON にできる形にする
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    raise TypeError(f"not serializable: {type(value)}")


def response(status: int, body) -> dict:
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store"},
        "body": json.dumps(body, ensure_ascii=False, default=_default),
    }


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


def text(data: dict, key: str, max_len: int, default: str = "") -> str:
    value = str(data.get(key) or default).strip()
    if not value:
        raise ApiError(400, f"{key} is required")
    if len(value) > max_len:
        raise ApiError(400, f"{key} must be {max_len} characters or less")
    return value


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def new_image_id() -> str:
    # 時刻順に並ぶ ID（ミリ秒 + ランダム）。英数字とハイフンだけにする（S3 のキーにも使う）
    return f"{int(time.time() * 1000):013d}-{secrets.token_hex(4)}"


def view_url(key: str | None) -> str | None:
    """非公開のバケットの画像を、短い時間だけ見られる URL にする。"""
    if not key:
        return None
    return s3.generate_presigned_url(
        "get_object", Params={"Bucket": BUCKET_NAME, "Key": key}, ExpiresIn=VIEW_URL_EXPIRES
    )


# ------------------------------------------------------------
# POST /api/uploads
# ------------------------------------------------------------
def create_upload(event) -> dict:
    data = parse_body(event)
    title = text(data, "title", 60)
    owner = text(data, "owner", 30, default="guest")
    content_type = str(data.get("contentType") or "")
    test_mode = str(data.get("testMode") or "none")

    # 1. API での確認（ここで断れば、S3 に何も置かれない）
    if content_type not in ALLOWED_TYPES:
        raise ApiError(400, f"contentType must be one of {sorted(ALLOWED_TYPES)}")
    if test_mode not in TEST_MODES:
        raise ApiError(400, f"testMode must be one of {sorted(TEST_MODES)}")
    size = data.get("size")
    if isinstance(size, int) and size > MAX_UPLOAD_BYTES:
        # 画面が申告した大きさ。うそをつかれても、2. の POST ポリシーで S3 が断る
        raise ApiError(400, f"file is too large (max {MAX_UPLOAD_BYTES} bytes)")

    image_id = new_image_id()
    key = f"uploads/{image_id}.{ALLOWED_TYPES[content_type]}"
    now = now_iso()

    # 「アップロード待ち」の項目を先に作る。ワークフローはこの項目があるときだけ処理する（05 章）
    item = {
        "pk": f"IMG#{image_id}",
        "sk": "META",
        "imageId": image_id,
        "title": title,
        "owner": owner,
        "status": "WAITING_UPLOAD",
        "contentType": content_type,
        "key": key,
        "createdAt": now,
        "updatedAt": now,
        "expiresAt": int(time.time()) + 24 * 3600,  # 1 日アップロードされなければ TTL で消える
    }
    if test_mode != "none":
        item["testMode"] = test_mode
    table.put_item(Item=item)

    # 2. 署名付き URL（POST ポリシー）。条件に合わないアップロードは S3 が 403 で断る
    post = s3.generate_presigned_post(
        Bucket=BUCKET_NAME,
        Key=key,
        Fields={"Content-Type": content_type},
        Conditions=[
            {"Content-Type": content_type},                 # 申告した種類と同じであること
            ["content-length-range", 1, MAX_UPLOAD_BYTES],  # 大きさの上限
        ],
        ExpiresIn=UPLOAD_URL_EXPIRES,
    )
    return response(201, {
        "imageId": image_id,
        "key": key,
        "upload": post,  # {"url": ..., "fields": {...}}
        "maxBytes": MAX_UPLOAD_BYTES,
        "expiresIn": UPLOAD_URL_EXPIRES,
    })


# ------------------------------------------------------------
# GET /api/images/{imageId}
# ------------------------------------------------------------
PUBLIC_FIELDS = ["imageId", "title", "owner", "status", "createdAt", "updatedAt", "startedAt",
                 "publishedAt", "reason", "errorName", "testMode"]


def get_image(image_id: str) -> dict:
    if not image_id or len(image_id) > 40:
        raise ApiError(400, "invalid imageId")
    item = table.get_item(Key={"pk": f"IMG#{image_id}", "sk": "META"}).get("Item")
    if not item:
        raise ApiError(404, "image not found")

    body = {k: item[k] for k in PUBLIC_FIELDS if k in item}
    body["labels"] = json.loads(item.get("labelsJson") or "[]")
    moderation = json.loads(item.get("moderationJson") or "{}")
    body["moderationMax"] = moderation.get("max")
    # サムネイルは「公開」になった画像だけ見せる（確認待ち・非公開は見せない）
    body["thumbnailUrl"] = view_url(item.get("thumbKey")) if item.get("status") == "PUBLISHED" else None
    # reviewToken（タスクトークン）は秘密の値なので、絶対に返さない
    return response(200, body)


# ------------------------------------------------------------
# GET /api/feed
# ------------------------------------------------------------
def get_feed(event) -> dict:
    params = event.get("queryStringParameters") or {}
    try:
        limit = max(1, min(int(params.get("limit", "20")), 50))
    except ValueError:
        raise ApiError(400, "limit must be a number")
    # 新着フィードは、feed の Lambda（SQS から受け取る）が作る。新しい順に読む
    res = table.query(KeyConditionExpression=Key("pk").eq("FEED"), ScanIndexForward=False, Limit=limit)
    items = []
    for it in res.get("Items", []):
        items.append({
            "imageId": it.get("imageId"),
            "title": it.get("title"),
            "owner": it.get("owner"),
            "labels": it.get("labels", []),
            "publishedAt": it.get("publishedAt"),
            "thumbnailUrl": view_url(it.get("thumbKey")),
        })
    return response(200, {"items": items})


def handler(event, context):
    route = event.get("routeKey", "")
    try:
        if route == "POST /api/uploads":
            return create_upload(event)
        if route == "GET /api/images/{imageId}":
            return get_image((event.get("pathParameters") or {}).get("imageId", ""))
        if route == "GET /api/feed":
            return get_feed(event)
        if route == "GET /api/health":
            return response(200, {"ok": True, "time": now_iso()})
        return response(404, {"message": "not found"})
    except ApiError as e:
        return response(e.status, {"message": e.message})
