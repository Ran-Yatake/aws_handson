"""視聴ページの API（API Gateway の HTTP API から呼ばれる）。

POST /api/chat/token   チャットトークンを発行する（ニックネームだけの簡易な参加。06 章）
GET  /api/wallet       架空の応援ポイントの残りを返す（はじめて来た人には 3000 pt を配る）
POST /api/cheers       応援（投げ銭風）を受け付ける。架空のポイントを減らし、DynamoDB に書く（05 章）
POST /api/votes        投票を受け付ける。1 人 1 票（05 章）
GET  /api/archives     見逃し配信（アーカイブ）の一覧を返す。MP4 とサムネイルは署名付き URL（07 章）
GET  /api/health       動作確認

学習用の簡略化: この API には認証がありません。「視聴者 ID」はブラウザが作ったランダムな値で、
なりすましを防げません（README・01 章の WARNING を参照）。
実際のお金は扱いません。「ポイント」は、この教材の中だけの架空のものです。
"""
import base64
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

TABLE_NAME = os.environ["TABLE_NAME"]
ROOM_ARN = os.environ["ROOM_ARN"]
BUCKET_NAME = os.environ["BUCKET_NAME"]
REGION = os.environ.get("AWS_REGION", "ap-northeast-1")
INITIAL_POINTS = int(os.environ.get("INITIAL_POINTS", "3000"))
CHAT_SESSION_MINUTES = int(os.environ.get("CHAT_SESSION_MINUTES", "60"))
NG_WORDS = [w.strip().lower() for w in os.environ.get("NG_REPLACE_WORDS", "").split(",") if w.strip()]

# 応援の金額（架空のポイント）とスタンプは、決まったものから選ぶ（自由な文を重ねないので、荒らしに強い）
CHEER_POINTS = {100, 500, 1000}
CHEER_STAMPS = {"clap": "👏 拍手", "star": "⭐ すごい", "heart": "💖 だいすき", "fire": "🔥 もりあがる"}
VIEWER_ID = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
ONE_DAY = 24 * 60 * 60

table = boto3.resource("dynamodb").Table(TABLE_NAME)
ivschat = boto3.client("ivschat")
s3 = boto3.client(
    "s3",
    region_name=REGION,
    endpoint_url=f"https://s3.{REGION}.amazonaws.com",
    config=Config(signature_version="s3v4", s3={"addressing_style": "virtual"}),
)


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


def viewer_id_of(data: dict) -> str:
    viewer_id = str(data.get("viewerId") or "")
    if not VIEWER_ID.match(viewer_id):
        raise ApiError(400, "viewerId が正しくありません（8〜64 文字の英数字・_・-）")
    return viewer_id


def nickname_of(data: dict) -> str:
    nickname = str(data.get("nickname") or "").strip()
    if not 1 <= len(nickname) <= 20:
        raise ApiError(400, "ニックネームは 1〜20 文字にしてください")
    lowered = nickname.lower()
    if any(word in lowered for word in NG_WORDS) or re.search(r"https?://", lowered):
        raise ApiError(400, "そのニックネームは使えません")
    return nickname


def now_epoch() -> int:
    return int(time.time())


# ------------------------------------------------------------
# チャットトークン（06 章）
# ------------------------------------------------------------
def create_chat_token(event) -> dict:
    data = parse_body(event)
    viewer_id = viewer_id_of(data)
    nickname = nickname_of(data)

    # 出入り禁止（BAN）にした人には、トークンを出さない（tools/chat_admin.py ban）
    ban = table.get_item(Key={"pk": "BAN", "sk": viewer_id}).get("Item")
    if ban and int(ban.get("expiresAt", 0)) > now_epoch():
        raise ApiError(403, "このチャットには参加できません（モデレーターによる制限）")

    # ★ 視聴者に渡すのは SEND_MESSAGE（送信）だけ。削除・切断（DELETE_MESSAGE / DISCONNECT_USER）は渡さない
    result = ivschat.create_chat_token(
        roomIdentifier=ROOM_ARN,
        userId=viewer_id,
        capabilities=["SEND_MESSAGE"],
        sessionDurationInMinutes=CHAT_SESSION_MINUTES,
        attributes={"displayName": nickname, "role": "viewer"},
    )
    return response(200, {
        "token": result["token"],
        "tokenExpirationTime": str(result["tokenExpirationTime"]),
        "sessionExpirationTime": str(result["sessionExpirationTime"]),
        "userId": viewer_id,
    })


# ------------------------------------------------------------
# 架空のポイント（05 章）
# ------------------------------------------------------------
def ensure_wallet(viewer_id: str) -> int:
    """財布がなければ作る（はじめての人に INITIAL_POINTS を配る）。残りを返す。"""
    try:
        table.put_item(
            Item={"pk": "WALLET", "sk": viewer_id, "balance": INITIAL_POINTS, "expiresAt": now_epoch() + ONE_DAY},
            ConditionExpression="attribute_not_exists(pk)",
        )
        return INITIAL_POINTS
    except ClientError as e:
        if e.response["Error"]["Code"] != "ConditionalCheckFailedException":
            raise
    item = table.get_item(Key={"pk": "WALLET", "sk": viewer_id}, ConsistentRead=True)["Item"]
    return int(item["balance"])


def get_wallet(event) -> dict:
    params = event.get("queryStringParameters") or {}
    viewer_id = viewer_id_of(params)
    return response(200, {"viewerId": viewer_id, "balance": ensure_wallet(viewer_id)})


def post_cheer(event) -> dict:
    data = parse_body(event)
    viewer_id = viewer_id_of(data)
    nickname = nickname_of(data)
    try:
        points = int(data.get("points"))
    except (TypeError, ValueError):
        raise ApiError(400, "points は数値にしてください")
    if points not in CHEER_POINTS:
        raise ApiError(400, f"points は {sorted(CHEER_POINTS)} のどれかにしてください")
    stamp = str(data.get("stamp") or "clap")
    if stamp not in CHEER_STAMPS:
        raise ApiError(400, f"stamp は {sorted(CHEER_STAMPS)} のどれかにしてください")

    ensure_wallet(viewer_id)
    cheer_id = secrets.token_hex(4)
    created = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    try:
        # ★ 「残りから減らす」「応援を書く」「合計を増やす」を 1 つのトランザクションで行う（どれかが失敗したら全部やめる）
        table.meta.client.transact_write_items(TransactItems=[
            {"Update": {
                "TableName": TABLE_NAME,
                "Key": {"pk": "WALLET", "sk": viewer_id},
                "UpdateExpression": "SET balance = balance - :p",
                "ConditionExpression": "balance >= :p",
                "ExpressionAttributeValues": {":p": points},
            }},
            {"Put": {
                "TableName": TABLE_NAME,
                "Item": {"pk": "CHEER", "sk": f"{created}#{cheer_id}", "cheerId": cheer_id, "viewerId": viewer_id,
                         "nickname": nickname, "points": points, "stamp": stamp,
                         "expiresAt": now_epoch() + ONE_DAY},
            }},
            {"Update": {
                "TableName": TABLE_NAME,
                "Key": {"pk": "TOTAL", "sk": "CHEERS"},
                "UpdateExpression": "ADD points :p, cheerCount :one",
                "ExpressionAttributeValues": {":p": points, ":one": 1},
            }},
        ])
    except ClientError as e:
        if e.response["Error"]["Code"] == "TransactionCanceledException":
            reasons = [r.get("Code") for r in e.response.get("CancellationReasons", [])]
            if reasons and reasons[0] == "ConditionalCheckFailed":
                raise ApiError(409, "ポイントが足りません（架空のポイントです。翌日になると配り直されます）")
            raise ApiError(409, "混み合っています。少し待ってからもう一度送ってください")
        raise
    balance = ensure_wallet(viewer_id)
    # 画面への反映は、配信に埋め込まれる Timed Metadata で行う（ここでは受け付けたことだけ返す）
    return response(202, {"cheerId": cheer_id, "points": points, "stamp": stamp, "balance": balance})


# ------------------------------------------------------------
# 投票（05 章）
# ------------------------------------------------------------
def post_vote(event) -> dict:
    data = parse_body(event)
    viewer_id = viewer_id_of(data)
    poll_id = str(data.get("pollId") or "")
    option = str(data.get("option") or "")
    if not poll_id or not option:
        raise ApiError(400, "pollId と option が必要です")

    try:
        # ★ 「1 人 1 票の記録」と「数を 1 増やす」を同時に。どちらかの条件に合わなければ全体を取り消す
        table.meta.client.transact_write_items(TransactItems=[
            {"Put": {
                "TableName": TABLE_NAME,
                "Item": {"pk": f"VOTE#{poll_id}", "sk": viewer_id, "option": option,
                         "expiresAt": now_epoch() + ONE_DAY},
                "ConditionExpression": "attribute_not_exists(pk)",
            }},
            {"Update": {
                "TableName": TABLE_NAME,
                "Key": {"pk": "POLL", "sk": "CURRENT"},
                # counts は poll.py が「選択肢ごとに 0」で作っておく。ない選択肢は条件で弾く
                "UpdateExpression": "SET #counts.#opt = #counts.#opt + :one, updatedAt = :now",
                "ConditionExpression": "pollId = :pid AND #status = :open AND attribute_exists(#counts.#opt)",
                "ExpressionAttributeNames": {"#counts": "counts", "#opt": option, "#status": "status"},
                "ExpressionAttributeValues": {":one": 1, ":pid": poll_id, ":open": "OPEN", ":now": now_epoch()},
            }},
        ])
    except ClientError as e:
        if e.response["Error"]["Code"] == "TransactionCanceledException":
            reasons = [r.get("Code") for r in e.response.get("CancellationReasons", [])]
            if reasons and reasons[0] == "ConditionalCheckFailed":
                raise ApiError(409, "この投票には、もう投票しています")
            raise ApiError(409, "この投票は終わっているか、選択肢がありません")
        raise
    return response(202, {"pollId": poll_id, "option": option})


# ------------------------------------------------------------
# アーカイブ（07 章）
# ------------------------------------------------------------
def presign(key: str, expires: int = 3600) -> str:
    return s3.generate_presigned_url("get_object", Params={"Bucket": BUCKET_NAME, "Key": key}, ExpiresIn=expires)


def list_archives(event) -> dict:
    items = table.query(KeyConditionExpression=Key("pk").eq("ARCHIVE"), ScanIndexForward=False, Limit=10)["Items"]
    archives = []
    for item in items:
        entry = {
            "sessionId": item.get("sessionId"),
            "startedAt": item.get("startedAt"),
            "durationSec": int(item.get("durationMs", 0)) // 1000,
            "status": item.get("status"),
        }
        if item.get("thumbnailKey"):
            entry["thumbnailUrl"] = presign(item["thumbnailKey"])
        if item.get("status") == "COMPLETE" and item.get("mp4Key"):
            entry["mp4Url"] = presign(item["mp4Key"])
        archives.append(entry)
    return response(200, {"archives": archives})


ROUTES = {
    ("POST", "/api/chat/token"): create_chat_token,
    ("GET", "/api/wallet"): get_wallet,
    ("POST", "/api/cheers"): post_cheer,
    ("POST", "/api/votes"): post_vote,
    ("GET", "/api/archives"): list_archives,
    ("GET", "/api/health"): lambda event: response(200, {"ok": True}),
}


def handler(event, context):
    route = event.get("routeKey", "")  # 例: "POST /api/cheers"
    method, _, path = route.partition(" ")
    func = ROUTES.get((method, path))
    try:
        if not func:
            raise ApiError(404, "not found")
        return func(event)
    except ApiError as e:
        return response(e.status, {"message": e.message})
    except ClientError as e:
        print(f"AWS error: {e}")
        return response(500, {"message": "サーバーでエラーが起きました（CloudWatch Logs を確認してください）"})
