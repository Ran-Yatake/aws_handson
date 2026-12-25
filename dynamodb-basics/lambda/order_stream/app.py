"""ことり文具店：注文テーブルの変化（DynamoDB Streams）を受け取る関数。

イベントの種類（INSERT / MODIFY / REMOVE）を見分けて、ログに書く。
"""
import json


def log(level: str, message: str, **fields) -> None:
    print(json.dumps({"level": level, "message": message, **fields}, ensure_ascii=False))


def text(image: dict, name: str):
    """{"status": {"S": "PENDING"}} のような DynamoDB JSON から、値だけを取り出す。"""
    value = image.get(name) or {}
    return value.get("S") or value.get("N")


def is_ttl_delete(record: dict) -> bool:
    """TTL が消したレコードには、userIdentity に DynamoDB のサービスの名前が入る。"""
    who = record.get("userIdentity") or {}
    return who.get("type") == "Service" and who.get("principalId") == "dynamodb.amazonaws.com"


def process(record: dict) -> None:
    data = record["dynamodb"]
    old, new = data.get("OldImage", {}), data.get("NewImage", {})
    order_id = text(data["Keys"], "orderId")
    event = record["eventName"]

    if event == "INSERT":
        log("INFO", "新しい項目", order_id=order_id, status=text(new, "status"), amount=text(new, "amount"))
    elif event == "MODIFY":
        before, after = text(old, "status"), text(new, "status")
        if before != after:
            log("INFO", "状態が変わりました", order_id=order_id, before=before, after=after)
        else:
            log("INFO", "状態以外が変わりました", order_id=order_id)
    elif event == "REMOVE":
        reason = "期限切れ（TTL）" if is_ttl_delete(record) else "人やアプリの操作"
        log("INFO", "削除されました", order_id=order_id, reason=reason, status=text(old, "status"))


def handler(event, context):
    records = event.get("Records", [])
    log("INFO", "バッチを受け取りました", count=len(records))
    for record in records:
        try:
            process(record)
        except Exception as e:  # 失敗した場所を返すと、そこから後ろだけがやり直しになる
            seq = record.get("dynamodb", {}).get("SequenceNumber")
            log("ERROR", "処理に失敗しました", error=str(e), sequence_number=seq)
            if not seq:
                raise
            return {"batchItemFailures": [{"itemIdentifier": seq}]}
    return {"batchItemFailures": []}


lambda_handler = handler  # コンソールの既定のハンドラー名（lambda_function.lambda_handler）でも動くように
