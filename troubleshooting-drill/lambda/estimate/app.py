"""とびうお便：箱の数から送料を見積もる。GET /estimate?parcels=3"""
import json
import time

MAX_PARCELS = 60
MB = 1024 * 1024


def load_rate_table(parcels: int) -> bytearray:
    """箱ごとの料金表をメモリに読み込む（練習用の代わり：1 箱あたり 3 MB）"""
    return bytearray(b"\x01") * (parcels * 3 * MB)


def ask_carriers(parcels: int) -> None:
    """箱ごとに、配送会社の空きを問い合わせる（練習用の代わり：1 箱あたり 0.1 秒）"""
    time.sleep(parcels * 0.1)


def reply(status: int, body: dict) -> dict:
    return {
        "statusCode": status,
        "headers": {"content-type": "application/json; charset=utf-8"},
        "body": json.dumps(body, ensure_ascii=False),
    }


def handler(event, context):
    raw = (event.get("queryStringParameters") or {}).get("parcels", "1")
    if not raw.isdigit() or not 1 <= int(raw) <= MAX_PARCELS:
        return reply(400, {"message": f"parcels は 1〜{MAX_PARCELS} の数字にしてください"})
    parcels = int(raw)
    print(json.dumps({"level": "INFO", "message": "見積もり開始", "parcels": parcels}, ensure_ascii=False))
    table = load_rate_table(parcels)
    print(json.dumps({"level": "INFO", "message": "料金表を読み込みました", "parcels": parcels}, ensure_ascii=False))
    ask_carriers(parcels)
    del table
    print(json.dumps({"level": "INFO", "message": "見積もり完了", "parcels": parcels}, ensure_ascii=False))
    return reply(200, {"parcels": parcels, "yen": 480 + 320 * (parcels - 1)})
