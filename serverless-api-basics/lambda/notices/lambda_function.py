"""そらいろクラブのお知らせ掲示板 API（sorairo-notices-api）。

API Gateway（HTTP API・ペイロード形式 2.0）から呼ばれ、DynamoDB のテーブルを読み書きします。
04 章ではコンソールのコードエディタに貼り付け、07 章では CDK が同じファイルをデプロイします。

ルート（routeKey）:
  GET    /notices             お知らせの一覧（新しい順）
  POST   /notices             お知らせを投稿する
  DELETE /notices/{noticeId}  お知らせを削除する

環境変数:
  TABLE_NAME   DynamoDB のテーブル名（必須。例: sorairo-notices）
  MAX_NOTICES  一覧で返す最大の件数（既定 50）
  CLUB_NAME    クラブの名前（一覧の応答に入れる）

★ 学習用：認証はありません（だれでも投稿・削除できます）。本番では認証を付けます（09 章）。
"""
import base64
import json
import os
import secrets
import time
import uuid
from datetime import datetime, timedelta, timezone

import boto3
from botocore.exceptions import ClientError

# ---- ここはコールドスタートのときに 1 回だけ動く（実行環境が再利用される間は使い回す） ----
JST = timezone(timedelta(hours=9))
ENV_ID = uuid.uuid4().hex[:8]  # この実行環境の目印
_invocations = 0
_table = None  # DynamoDB のテーブル（最初に使うときに作り、使い回す）

CATEGORIES = ("お知らせ", "持ち物", "行事", "おやつ")
LIMITS = {"title": 40, "body": 400, "author": 20}


def get_table():
    """boto3 のテーブルを 1 回だけ作って使い回す（毎回作ると遅くなる）。"""
    global _table
    if _table is None:
        table_name = os.environ["TABLE_NAME"]  # 設定し忘れると KeyError → 500 になる
        _table = boto3.resource("dynamodb").Table(table_name)
    return _table


def respond(status: int, body) -> dict:
    """HTTP API に返す形（ステータスコード・ヘッダー・本文）を作る。"""
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json; charset=utf-8"},
        "body": json.dumps(body, ensure_ascii=False),
    }


def read_json_body(event) -> dict:
    """リクエストの本文（JSON）を辞書にする。読めなければ ValueError。"""
    raw = event.get("body") or ""
    if event.get("isBase64Encoded"):
        raw = base64.b64decode(raw).decode("utf-8")
    if not raw:
        raise ValueError("本文（JSON）がありません")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        raise ValueError("本文が JSON として読めません")
    if not isinstance(data, dict):
        raise ValueError("本文は JSON のオブジェクト（{...}）にしてください")
    return data


def validate_notice(data: dict) -> dict:
    """投稿の中身を確かめ、保存する形に整える。おかしければ ValueError。"""
    notice = {}
    for field in ("title", "body", "author"):
        value = str(data.get(field, "")).strip()
        if not value:
            raise ValueError(f"{field} は必須です")
        if len(value) > LIMITS[field]:
            raise ValueError(f"{field} は {LIMITS[field]} 文字以内にしてください")
        notice[field] = value
    category = str(data.get("category", "お知らせ")).strip() or "お知らせ"
    if category not in CATEGORIES:
        raise ValueError(f"category は {' / '.join(CATEGORIES)} のどれかにしてください")
    notice["category"] = category
    return notice


def list_notices(event) -> dict:
    limit = int(os.environ.get("MAX_NOTICES", "50"))
    # ★ 学習用に Scan（テーブル全体を読む）を使う。件数が増えたら Query + GSI にする（09 章）
    items = []
    kwargs = {}
    while True:
        page = get_table().scan(**kwargs)
        items.extend(page.get("Items", []))
        if "LastEvaluatedKey" not in page:
            break
        kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]
    items.sort(key=lambda x: x.get("createdAt", ""), reverse=True)
    return respond(200, {
        "club": os.environ.get("CLUB_NAME", "そらいろクラブ"),
        "count": len(items[:limit]),
        "items": items[:limit],
        # 06 章の観察用：どの実行環境が返したか・コールドスタートだったか
        "meta": {"envId": ENV_ID, "coldStart": _invocations == 1, "invocationsInThisEnv": _invocations},
    })


def create_notice(event) -> dict:
    notice = validate_notice(read_json_body(event))
    now = datetime.now(JST)
    # 時刻 + ランダムな文字で、重なりにくい ID を作る（例: 20261222-153000-a1b2c3）
    notice["noticeId"] = now.strftime("%Y%m%d-%H%M%S-") + secrets.token_hex(3)
    notice["createdAt"] = now.isoformat(timespec="seconds")
    # 同じ ID がすでにあれば書かない（上書きの事故を防ぐ条件付き書き込み）
    get_table().put_item(Item=notice, ConditionExpression="attribute_not_exists(noticeId)")
    print(json.dumps({"msg": "投稿しました", "noticeId": notice["noticeId"]}, ensure_ascii=False))
    return respond(201, notice)


def delete_notice(event) -> dict:
    notice_id = (event.get("pathParameters") or {}).get("noticeId", "")
    if not notice_id or len(notice_id) > 64:
        raise ValueError("noticeId が正しくありません")
    try:
        # あるときだけ消す（ないものを消そうとしたら 404 を返すため）
        get_table().delete_item(Key={"noticeId": notice_id}, ConditionExpression="attribute_exists(noticeId)")
    except ClientError as e:
        if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
            return respond(404, {"error": f"お知らせ {notice_id} は見つかりません"})
        raise
    print(json.dumps({"msg": "削除しました", "noticeId": notice_id}, ensure_ascii=False))
    return respond(200, {"deleted": notice_id})


ROUTES = {
    "GET /notices": list_notices,
    "POST /notices": create_notice,
    "DELETE /notices/{noticeId}": delete_notice,
}


def lambda_handler(event, context):
    global _invocations
    _invocations += 1
    started = time.time()
    route_key = event.get("routeKey", "")
    print(json.dumps({"msg": "request", "routeKey": route_key, "envId": ENV_ID,
                      "coldStart": _invocations == 1, "requestId": context.aws_request_id}, ensure_ascii=False))

    handler = ROUTES.get(route_key)
    if handler is None:
        return respond(404, {"error": f"このルートはありません: {route_key or '(routeKey なし)'}"})

    try:
        result = handler(event)
    except ValueError as e:  # 入力の間違い → 400
        result = respond(400, {"error": str(e)})
    except ClientError as e:  # DynamoDB のエラー（権限がない・テーブルがない など）→ 500
        code = e.response["Error"]["Code"]
        print(json.dumps({"msg": "DynamoDB のエラー", "code": code, "detail": str(e)}, ensure_ascii=False))
        # ★ 学習用にエラーの種類（code）だけ返す。本番では中身を外に出さず、ログで調べる
        result = respond(500, {"error": "データベースの操作に失敗しました", "code": code})

    print(json.dumps({"msg": "response", "status": result["statusCode"],
                      "ms": round((time.time() - started) * 1000)}, ensure_ascii=False))
    return result
