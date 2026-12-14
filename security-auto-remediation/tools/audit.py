"""監査ログ（DynamoDB）を新しい順に表示する。

    python audit.py               # 新しい 20 件
    python audit.py --limit 50    # 新しい 50 件
    python audit.py --watch       # 15 秒ごとに表示し直す（Ctrl + C で止める）
"""
import argparse
import datetime as dt
import time

import boto3
from boto3.dynamodb.conditions import Key

from stack_outputs import REGION, get

ACTION_JA = {
    "AUTO_FIXED": "自動修復",
    "DRY_RUN": "DRY_RUN",
    "SKIPPED": "修復不要",
    "NOTIFY_ONLY": "通知のみ",
    "NOTIFIED": "通知",
    "RECORDED": "記録のみ",
    "FAILED": "★失敗",
    "APPROVAL_REQUESTED": "承認依頼",
    "ISOLATED": "★隔離",
    "REJECTED": "却下",
    "TIMEOUT": "期限切れ",
    "NOT_OWNED": "対象外",
}


def local(iso: str) -> str:
    try:
        return dt.datetime.fromisoformat(iso).astimezone().strftime("%m/%d %H:%M:%S")
    except ValueError:
        return iso


def show(limit: int) -> None:
    table = boto3.resource("dynamodb", region_name=REGION).Table(get("AuditTableName"))
    items = table.query(KeyConditionExpression=Key("pk").eq("AUDIT"), ScanIndexForward=False, Limit=limit)["Items"]
    print(f"{'時刻':<15}{'種類':<13}{'結果':<11}{'深刻度':<9}{'対象':<26}内容")
    print("-" * 110)
    for it in items:
        mark = "[訓練]" if it.get("drill") else ""
        mark += "[DRY]" if it.get("dryRun") and it.get("action") in ("DRY_RUN",) else ""
        print(f"{local(it['at']):<15}{it['kind']:<13}{ACTION_JA.get(it['action'], it['action']):<11}"
              f"{it['severity']:<9}{str(it['resource'])[:24]:<26}{mark}{it['summary'][:60]}")
    if not items:
        print("（まだ記録がありません）")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--limit", type=int, default=20)
    p.add_argument("--watch", action="store_true")
    args = p.parse_args()
    if not args.watch:
        show(args.limit)
        return
    try:
        while True:
            print(time.strftime("\n=== %H:%M:%S ==="))
            show(args.limit)
            time.sleep(15)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
