"""ブルー/グリーンデプロイのライフサイクルフック（06 章）。

ECS が POST_TEST_TRAFFIC_SHIFT（テスト用のリスナーが新しい版＝グリーンに向いた直後）で呼ぶ。
1. WAIT_SECONDS の間は IN_PROGRESS を返して待つ（そのあいだに、学生がブラウザでテスト用の URL を開いて確かめられる）
2. テスト用のリスナー（:8080）の /health と /api/version を呼んで、グリーンが正しく動くかを確かめる
3. 成功なら SUCCEEDED（本番のトラフィックを切り替える）、3 回続けて失敗なら FAILED（ロールバック）
"""
import json
import os
import time
import urllib.error
import urllib.request

TEST_URL = os.environ["TEST_URL"].rstrip("/")
WAIT_SECONDS = int(os.environ.get("WAIT_SECONDS", "90"))
MAX_ATTEMPTS = 3


def _get_json(path: str) -> tuple[int, dict]:
    try:
        with urllib.request.urlopen(f"{TEST_URL}{path}", timeout=5) as res:
            return res.status, json.loads(res.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, {}
    except Exception as e:  # noqa: BLE001
        return 0, {"error": repr(e)}


def handler(event, context):
    stage = event.get("lifecycleStage")
    details = event.get("hookDetails") or {}
    now = time.time()
    started = float(details.get("startedAt", now))
    attempts = int(details.get("attempts", 0))
    print(json.dumps({"stage": stage, "elapsed": round(now - started), "attempts": attempts}))

    # ① テスト用の URL を人が確かめられるように、しばらく待つ
    if now - started < WAIT_SECONDS:
        return {
            "hookStatus": "IN_PROGRESS",
            "callBackDelay": 30,
            "hookDetails": {"startedAt": str(started), "attempts": str(attempts)},
        }

    # ② テスト用のリスナー経由で、グリーンを確かめる
    health_status, health = _get_json("/health")
    _, version = _get_json("/api/version")
    attempts += 1
    print(json.dumps({"check": "test-listener", "health": health_status, "body": health, "version": version}, ensure_ascii=False))

    if health_status == 200:
        print(f"テスト用のリスナーで新しい版を確かめました: {version.get('version')}（{version.get('release')}）")
        return {"hookStatus": "SUCCEEDED"}
    if attempts >= MAX_ATTEMPTS:
        print("テスト用のリスナーで新しい版が正しく動きませんでした。ロールバックします")
        return {"hookStatus": "FAILED"}
    return {
        "hookStatus": "IN_PROGRESS",
        "callBackDelay": 30,
        "hookDetails": {"startedAt": str(started), "attempts": str(attempts)},
    }
