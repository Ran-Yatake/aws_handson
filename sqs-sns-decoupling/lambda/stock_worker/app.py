"""しおり堂：在庫引当の係（SQS のキューから注文を受け取って、在庫を引き当てる）

05 章ではコンソールのコードエディタに貼り付けて使い、07 章では CDK がこのファイルをそのまま使います。

★ 学習用の簡略化：在庫は DynamoDB などに保存せず、プログラムの中の辞書で持っています。
  本番では、在庫はデータベースに置き、「同じ注文を 2 回処理しても在庫が 2 回減らない」
  （冪等性）ようにします。

環境変数:
  FAIL_BOOK_IDS  … わざと失敗させる本の ID（カンマ区切り）。既定は BK-999。
                   この本の注文は「在庫システムの障害」として、毎回エラーになる。
                   NONE など、どの本にも当たらない値にすると、失敗しなくなる（＝障害が直った）
  FAILURE_MODE   … partial（既定）: 失敗したメッセージだけを batchItemFailures で返す
                   raise          : 1 件でも失敗したら例外を投げる（バッチ全体がやり直しになる）
"""
import json
import os

# 架空の本の在庫（学習用。関数が動いている間だけの値）
STOCK = {
    "BK-101": 12,  # 雨の日の図書館
    "BK-102": 8,   # ねこと月夜の文房具店
    "BK-103": 5,   # はじめての天体観測ノート
    "BK-104": 20,  # 港町しおり日記
    "BK-105": 3,   # 古地図でめぐる架空の町
}

FAIL_BOOK_IDS = {
    s.strip() for s in os.environ.get("FAIL_BOOK_IDS", "BK-999").split(",") if s.strip()
}
FAILURE_MODE = os.environ.get("FAILURE_MODE", "partial").strip().lower()


def log(level: str, message: str, **fields) -> None:
    """CloudWatch Logs で探しやすいように、1 行の JSON で出力する"""
    print(json.dumps({"level": level, "message": message, **fields}, ensure_ascii=False))


def parse_order(body: str) -> dict:
    """メッセージの本文から注文を取り出す。

    SNS から「raw メッセージ配信」なしで届いた場合は、本文が SNS の封筒（Type=Notification）
    になっているので、その中の Message を取り出す（06 章）。
    """
    data = json.loads(body)
    if isinstance(data, dict) and data.get("Type") == "Notification" and "Message" in data:
        data = json.loads(data["Message"])
    if not isinstance(data, dict) or "order_id" not in data or "book_id" not in data:
        raise ValueError("注文の形式ではありません（order_id と book_id が必要）")
    return data


def reserve(order: dict) -> str:
    """在庫を引き当てる。結果の説明を返す。失敗したら例外を投げる"""
    book_id = order["book_id"]
    qty = int(order.get("qty", 1))
    if book_id in FAIL_BOOK_IDS:
        # わざと失敗させる（在庫システムの障害のつもり）。何度やり直しても失敗する
        raise LookupError(f"在庫システムでエラーになりました: {book_id}")
    left = STOCK.get(book_id, 0)
    if left < qty:
        # 在庫が足りない・在庫データにない本は「お取り寄せ」として受け付ける（失敗にはしない）
        return f"お取り寄せで受け付けました（在庫 {left}・注文 {qty}）"
    STOCK[book_id] = left - qty
    return f"在庫を引き当てました（残り {STOCK[book_id]}）"


def handler(event, context):
    records = event.get("Records", [])
    log("INFO", "バッチを受け取りました", count=len(records), mode=FAILURE_MODE)

    failures = []
    for record in records:
        message_id = record.get("messageId", "?")
        receive_count = record.get("attributes", {}).get("ApproximateReceiveCount", "?")
        try:
            order = parse_order(record.get("body", ""))
            result = reserve(order)
            log("INFO", result, order_id=order["order_id"],
                book_id=order["book_id"], receive_count=receive_count)
        except Exception as e:  # 1 件の失敗で、ほかの注文を巻き込まない
            log("ERROR", "在庫の引き当てに失敗しました", message_id=message_id,
                receive_count=receive_count, error=str(e))
            failures.append({"itemIdentifier": message_id})

    if failures and FAILURE_MODE == "raise":
        # 例外を投げると、このバッチのメッセージは「すべて」キューに戻る（成功したものも）
        raise RuntimeError(f"{len(failures)} 件の注文が失敗したので、バッチ全体を失敗にします")

    # トリガーの「バッチアイテムの失敗をレポート」がオンのとき、ここに入れたものだけがキューに戻る
    # ★ オフのままだと、この戻り値は無視され、失敗したメッセージも「成功」として削除される
    log("INFO", "バッチの処理が終わりました", ok=len(records) - len(failures), failed=len(failures))
    return {"batchItemFailures": failures}


# コンソールで作った関数の既定のハンドラー名（lambda_function.lambda_handler）でも動くように
lambda_handler = handler
