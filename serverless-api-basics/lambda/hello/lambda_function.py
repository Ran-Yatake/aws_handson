"""03 章：はじめての Lambda 関数（sorairo-hello）。

コンソールのコードエディタに、このファイルの中身をそのまま貼り付けて使います。
- テストイベントの {"name": "..."} を読んで、あいさつを返す
- 環境変数 CLUB_NAME でクラブの名前を変えられる
- {"sleepSeconds": 5} を渡すと、わざと待つ（タイムアウトの実験用）
- 「コールドスタート」かどうかをログと戻り値に出す
"""
import json
import os
import time
import uuid

# ★ ここ（ハンドラの外）は、実行環境が作られたとき（コールドスタート）に 1 回だけ動く
ENV_ID = uuid.uuid4().hex[:8]  # この実行環境の目印（再利用されると同じ値になる）
INIT_AT = time.time()
_invocations = 0


def lambda_handler(event, context):
    global _invocations
    _invocations += 1
    cold_start = _invocations == 1  # この実行環境で 1 回目なら、コールドスタート

    club = os.environ.get("CLUB_NAME", "そらいろクラブ")
    name = str(event.get("name", "ゲスト"))[:30]

    # print の内容は CloudWatch Logs（/aws/lambda/sorairo-hello）に出る
    print(json.dumps({
        "msg": "hello が呼ばれました",
        "coldStart": cold_start,
        "envId": ENV_ID,
        "invocationsInThisEnv": _invocations,
        "requestId": context.aws_request_id,
    }, ensure_ascii=False))

    sleep_seconds = float(event.get("sleepSeconds", 0))
    if sleep_seconds > 0:
        print(f"{sleep_seconds} 秒待ちます（タイムアウトの実験）")
        time.sleep(sleep_seconds)

    return {
        "message": f"{name} さん、{club} へようこそ！",
        "coldStart": cold_start,
        "envId": ENV_ID,
        "invocationsInThisEnv": _invocations,
        "secondsSinceInit": round(time.time() - INIT_AT, 1),
        "remainingTimeMs": context.get_remaining_time_in_millis(),
        "memoryLimitMb": context.memory_limit_in_mb,
    }
