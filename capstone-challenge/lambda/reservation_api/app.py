"""ほたる市民ホール：予約 API（案 A サーバーレスの模範解答）

★ 自分の設計を終えてから読んでください。

ルート（API Gateway HTTP API・ペイロード形式 2.0 の routeKey）:
  GET    /events                        公演の一覧
  GET    /events/{eventId}/seats        席の空き状況
  POST   /reservations                  予約する（1〜4 席。全部取れるか、1 つも取らないか）
  GET    /reservations/{reservationId}  予約の確認（名前は返さない）
  DELETE /reservations/{reservationId}  キャンセル（席を戻し、名前も消す）

環境変数:
  TABLE_NAME      DynamoDB のテーブル名（必須）
  SLIP_QUEUE_URL  受付票の係に渡す SQS キューの URL（空なら送らない。手元で動かすとき用）

DynamoDB の項目（パーティションキー pk、ソートキー sk）:
  公演   pk=EVENTS              sk=<eventId>
  席     pk=EVENT#<eventId>     sk=SEAT#<seatId>   … reservationId があれば予約済み
  予約   pk=RESERVATION#<id>    sk=DETAIL          … 名前はここだけに入る
  受付済みキー pk=IDEMPOTENCY#<key> sk=KEY         … 追加の依頼 2（二重送信）で使う
"""
import base64
import hashlib
import json
import os
import random
import re
import secrets
import time
from datetime import datetime, timedelta, timezone

import boto3
from botocore.exceptions import ClientError

JST = timezone(timedelta(hours=9))
MAX_SEATS = 4
MAX_NAME = 20
KEEP_DAYS = 30             # 公演が終わってから、予約（名前を含む）を残す日数
IDEMPOTENCY_HOURS = 24     # 二重送信を見分けるキーを覚えておく時間
MAX_TRIES = 6              # トランザクションがぶつかったときに試す回数
SEAT_RE = re.compile(r"[A-Z]-[0-9]{1,2}")
ID_RE = re.compile(r"[A-Za-z0-9_-]{1,64}")

_ddb = None
_sqs = None


def ddb():
    """DynamoDB のクライアント（最初に 1 回だけ作り、使い回す）。Python の型のまま渡せる"""
    global _ddb
    if _ddb is None:
        _ddb = boto3.resource("dynamodb").meta.client
    return _ddb


def table() -> str:
    return os.environ["TABLE_NAME"]


class ApiError(Exception):
    """決まった形のエラーを返すための例外"""

    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def log(message: str, **fields) -> None:
    """1 行の JSON で出す。★ 名前と、予約番号の全体は、ログに書かない"""
    print(json.dumps({"message": message, **fields}, ensure_ascii=False))


def short(reservation_id: str) -> str:
    return reservation_id[:10] + "…"


def respond(status: int, body: dict) -> dict:
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store"},
        "body": json.dumps(body, ensure_ascii=False),
    }


# ---------------------------------------------------------------- 入力の確認
def read_body(event: dict) -> dict:
    raw = event.get("body") or ""
    try:
        if event.get("isBase64Encoded"):
            raw = base64.b64decode(raw).decode("utf-8")
        data = json.loads(raw)
    except ValueError:  # JSON・base64・文字コードの誤りは、どれも ValueError の仲間
        raise ApiError(400, "INVALID_INPUT", "本文を JSON で送ってください")
    if not isinstance(data, dict):
        raise ApiError(400, "INVALID_INPUT", "本文は JSON のオブジェクトにしてください")
    return data


def validate(data: dict) -> tuple[str, list[str], str]:
    event_id, seat_ids, name = data.get("eventId"), data.get("seatIds"), data.get("name")
    if not isinstance(event_id, str) or not ID_RE.fullmatch(event_id):
        raise ApiError(400, "INVALID_INPUT", "eventId が正しくありません")
    if not isinstance(seat_ids, list) or not 1 <= len(seat_ids) <= MAX_SEATS:
        raise ApiError(400, "INVALID_INPUT", f"席は 1〜{MAX_SEATS} 席で選んでください")
    if not all(isinstance(s, str) and SEAT_RE.fullmatch(s) for s in seat_ids):
        raise ApiError(400, "INVALID_INPUT", "席の番号が正しくありません")
    if len(set(seat_ids)) != len(seat_ids):
        raise ApiError(400, "INVALID_INPUT", "同じ席が 2 回入っています")
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > MAX_NAME or not name.strip().isprintable():
        raise ApiError(400, "INVALID_INPUT", f"お名前は 1〜{MAX_NAME} 文字で入れてください")
    return event_id, seat_ids, name.strip()


# ---------------------------------------------------------------- 読む
def query_all(pk: str) -> list[dict]:
    """1 つのパーティションを全部読む。強い整合性なので、予約した直後でも新しい状態が見える"""
    items, kwargs = [], {}
    while True:
        page = ddb().query(TableName=table(), KeyConditionExpression="pk = :pk",
                           ExpressionAttributeValues={":pk": pk}, ConsistentRead=True, **kwargs)
        items += page.get("Items", [])
        if "LastEvaluatedKey" not in page:
            return items
        kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]


def get_one(pk: str, sk: str) -> dict | None:
    return ddb().get_item(TableName=table(), Key={"pk": pk, "sk": sk}, ConsistentRead=True).get("Item")


def get_event(event_id: str) -> dict:
    item = get_one("EVENTS", event_id) if ID_RE.fullmatch(event_id) else None
    if item is None:
        raise ApiError(404, "NOT_FOUND", "公演が見つかりません")
    return item


def list_events(event: dict) -> dict:
    items = [{
        "eventId": i["sk"], "title": i["title"], "venue": i["venue"],
        "startsAt": i["startsAt"], "saleStartsAt": i["saleStartsAt"], "price": int(i["price"]),
    } for i in query_all("EVENTS")]
    return respond(200, {"events": items})


def list_seats(event: dict) -> dict:
    event_id = event["pathParameters"]["eventId"]
    get_event(event_id)
    seats = [{
        "seatId": i["sk"].removeprefix("SEAT#"),
        # ★ だれが予約したか（予約番号）は返さない。空いているかどうかだけを返す
        "status": "reserved" if "reservationId" in i else "available",
    } for i in query_all(f"EVENT#{event_id}")]
    seats.sort(key=lambda s: (s["seatId"].split("-")[0], int(s["seatId"].split("-")[1])))
    return respond(200, {"eventId": event_id, "seats": seats})


def public_view(item: dict) -> dict:
    """公開 API で返してよい項目だけを選ぶ（名前は入れない）"""
    return {k: item[k] for k in ("reservationId", "eventId", "seatIds", "status", "createdAt")}


def load_reservation(event: dict) -> dict:
    reservation_id = event["pathParameters"]["reservationId"]
    item = get_one(f"RESERVATION#{reservation_id}", "DETAIL") if ID_RE.fullmatch(reservation_id) else None
    if item is None:
        raise ApiError(404, "NOT_FOUND", "予約が見つかりません")
    return item


def get_reservation(event: dict) -> dict:
    return respond(200, public_view(load_reservation(event)))


# ---------------------------------------------------------------- 書く
def transact(items: list[dict]) -> list[dict] | None:
    """全部成功か、全部なしか。成功なら None、条件に合わなければ理由の一覧を返す。

    ほかの人のトランザクションとぶつかっただけ（TransactionConflict）のときは、少し待ってやり直す。
    AWS SDK は、この場合を自動ではやり直さない。
    """
    for attempt in range(MAX_TRIES):
        try:
            ddb().transact_write_items(TransactItems=items)
            return None
        except ClientError as e:
            if e.response["Error"]["Code"] != "TransactionCanceledException":
                raise
            reasons = e.response.get("CancellationReasons", [])
            codes = {r.get("Code") for r in reasons}
            if "ConditionalCheckFailed" in codes:
                return reasons
            if not codes & {"TransactionConflict", "ThrottlingError", "ProvisionedThroughputExceeded"}:
                raise
        time.sleep(random.uniform(0, 0.05 * 2 ** attempt))  # 待ち時間をばらけさせる（ジッター）
    raise ApiError(503, "BUSY", "混み合っています。少し待ってから、もう一度お試しください")


def replay(key_pk: str, digest: str) -> dict | None:
    """同じ Idempotency-Key で受け付け済みなら、前と同じ答えを返す"""
    seen = get_one(key_pk, "KEY")
    if seen is None:
        return None
    if seen["digest"] != digest:
        raise ApiError(400, "INVALID_INPUT", "同じ Idempotency-Key で、ちがう内容が送られました")
    return respond(201, json.loads(seen["reply"]))


def create_reservation(event: dict) -> dict:
    event_id, seat_ids, name = validate(read_body(event))

    key = (event.get("headers") or {}).get("idempotency-key", "")
    if key and not ID_RE.fullmatch(key):
        raise ApiError(400, "INVALID_INPUT", "Idempotency-Key が正しくありません")
    key_pk = f"IDEMPOTENCY#{key}"
    digest = hashlib.sha256(json.dumps([event_id, sorted(seat_ids), name]).encode()).hexdigest()
    if key and (done := replay(key_pk, digest)):
        return done

    show = get_event(event_id)
    now = datetime.now(JST)
    if now < datetime.fromisoformat(show["saleStartsAt"]):
        raise ApiError(409, "NOT_ON_SALE", "この公演は、まだ発売前です")

    reservation_id = "R-" + secrets.token_hex(16)  # 推測できない番号（128 ビットの乱数）
    keep_from = max(now, datetime.fromisoformat(show["startsAt"]))
    detail = {
        "pk": f"RESERVATION#{reservation_id}", "sk": "DETAIL",
        "reservationId": reservation_id, "eventId": event_id, "seatIds": seat_ids,
        "status": "confirmed", "createdAt": now.isoformat(timespec="seconds"),
        "name": name, "slipStatus": "pending",
        "expiresAt": int((keep_from + timedelta(days=KEEP_DAYS)).timestamp()),  # TTL で自動削除
    }

    # ★ 二重予約を防ぐ中心。「席がある、かつ、まだだれの予約も付いていない」ときだけ書く。
    #   確認と書き込みを DynamoDB が 1 つの操作として行うので、間に割り込まれない。
    items = [{"Update": {
        "TableName": table(),
        "Key": {"pk": f"EVENT#{event_id}", "sk": f"SEAT#{seat_id}"},
        "UpdateExpression": "SET reservationId = :rid",
        "ConditionExpression": "attribute_exists(pk) AND attribute_not_exists(reservationId)",
        "ExpressionAttributeValues": {":rid": reservation_id},
        "ReturnValuesOnConditionCheckFailure": "ALL_OLD",
    }} for seat_id in seat_ids]
    items.append({"Put": {"TableName": table(), "Item": detail,
                          "ConditionExpression": "attribute_not_exists(pk)"}})
    if key:
        items.append({"Put": {"TableName": table(), "ConditionExpression": "attribute_not_exists(pk)", "Item": {
            "pk": key_pk, "sk": "KEY", "digest": digest,
            "reply": json.dumps(public_view(detail)),  # 名前は入れない
            "expiresAt": int((now + timedelta(hours=IDEMPOTENCY_HOURS)).timestamp()),
        }}})

    reasons = transact(items)
    if reasons is not None:
        # 同じキーの 2 通が同時に届いたとき、負けた方はここで前の答えを返す
        if key and (done := replay(key_pk, digest)):
            return done
        failed = [r for r in reasons[:len(seat_ids)] if r.get("Code") == "ConditionalCheckFailed"]
        if any(not r.get("Item") for r in failed):  # 元の項目がない ＝ 席そのものがない
            raise ApiError(404, "NOT_FOUND", "その番号の席はありません")
        raise ApiError(409, "SEAT_TAKEN", "選んだ席は、ほかの方が予約しました。別の席を選んでください")

    log("予約を確定しました", reservation=short(reservation_id), eventId=event_id, seats=len(seat_ids))
    request_slip(reservation_id)
    return respond(201, public_view(detail))


def request_slip(reservation_id: str) -> None:
    """受付票の係に頼む。失敗しても、予約はすでに確定しているので、お客さんにはエラーを返さない。

    ★ 弱点：確定した直後にここで失敗すると、受付票の依頼が漏れる（予約の slipStatus が pending のまま）。
      スタッフ用の一覧で見つけられる。漏れをなくす方法は 08 章。
    """
    global _sqs
    url = os.environ.get("SLIP_QUEUE_URL", "")
    if not url:
        return
    try:
        if _sqs is None:
            _sqs = boto3.client("sqs")
        # 名前は送らない。係は、必要なら予約番号でテーブルを読む
        _sqs.send_message(QueueUrl=url, MessageBody=json.dumps({"reservationId": reservation_id}))
    except Exception as e:
        log("受付票の依頼に失敗しました", level="ERROR", reservation=short(reservation_id), error=type(e).__name__)


def cancel_reservation(event: dict) -> dict:
    item = load_reservation(event)
    reservation_id = item["reservationId"]
    items = [{"Delete": {"TableName": table(), "Key": {"pk": item["pk"], "sk": "DETAIL"},
                         "ConditionExpression": "attribute_exists(pk)"}}]
    # 自分の予約が付いている席だけを空ける（ほかの人の席を空けてしまわない）
    items += [{"Update": {
        "TableName": table(),
        "Key": {"pk": f"EVENT#{item['eventId']}", "sk": f"SEAT#{seat_id}"},
        "UpdateExpression": "REMOVE reservationId",
        "ConditionExpression": "reservationId = :rid",
        "ExpressionAttributeValues": {":rid": reservation_id},
    }} for seat_id in item["seatIds"]]
    if transact(items) is not None:  # 同時に 2 回キャンセルされたとき、負けた方
        raise ApiError(404, "NOT_FOUND", "予約が見つかりません")
    log("予約をキャンセルしました", reservation=short(reservation_id), eventId=item["eventId"])
    return respond(200, {"reservationId": reservation_id, "status": "cancelled"})


ROUTES = {
    "GET /events": list_events,
    "GET /events/{eventId}/seats": list_seats,
    "POST /reservations": create_reservation,
    "GET /reservations/{reservationId}": get_reservation,
    "DELETE /reservations/{reservationId}": cancel_reservation,
}


def handler(event, context):
    route = ROUTES.get(event.get("routeKey", ""))
    try:
        if route is None:
            raise ApiError(404, "NOT_FOUND", "その URL はありません")
        return route(event)
    except ApiError as e:
        return respond(e.status, {"error": {"code": e.code, "message": e.message}})
    except Exception as e:  # 中のくわしい事情は、ログにだけ書く
        code = e.response["Error"]["Code"] if isinstance(e, ClientError) else type(e).__name__
        log("予期しないエラーです", level="ERROR", route=event.get("routeKey"), error=code)
        return respond(500, {"error": {"code": "INTERNAL", "message": "サーバーでエラーが起きました"}})
