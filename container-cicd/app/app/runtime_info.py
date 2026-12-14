"""「いま、どのコンテナが返事をしたか」を調べる。

ECS（Fargate）は、コンテナに環境変数 ECS_CONTAINER_METADATA_URI_V4 を渡す。
その URL の /task から、タスクの ID や AZ（アベイラビリティーゾーン）が分かる。
"""
import json
import os
import urllib.request

APP_VERSION = os.environ.get("APP_VERSION", "local")


def _load_task_info() -> dict:
    base = os.environ.get("ECS_CONTAINER_METADATA_URI_V4")
    if not base:
        return {"taskId": "local", "az": "-"}
    try:
        with urllib.request.urlopen(f"{base}/task", timeout=1) as res:
            meta = json.loads(res.read())
        task_arn = meta.get("TaskARN", "")
        return {"taskId": task_arn.rsplit("/", 1)[-1][:8], "az": meta.get("AvailabilityZone", "-")}
    except Exception:  # noqa: BLE001
        return {"taskId": "unknown", "az": "-"}


TASK_INFO = _load_task_info()
