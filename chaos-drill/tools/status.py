"""お店の様子をまとめて見る（タスク・アラーム・スイッチ・実験）。

    python status.py            # 1 回表示する
    python status.py --watch    # 10 秒ごとに表示し直す（Ctrl + C で止める）
"""
import argparse
import datetime as dt
import json
import time

import boto3

from stack_outputs import REGION, get

ecs = boto3.client("ecs", region_name=REGION)
cloudwatch = boto3.client("cloudwatch", region_name=REGION)
ssm = boto3.client("ssm", region_name=REGION)
fis = boto3.client("fis", region_name=REGION)

SERVICES = [("storefront", "StorefrontService"), ("orders", "OrdersService"), ("inventory", "InventoryService")]
STATE_JA = {"OK": "OK", "ALARM": "★ALARM", "INSUFFICIENT_DATA": "データなし"}


def show_tasks() -> None:
    cluster = get("ClusterName")
    print("■ サービスとタスク")
    names = [get(key) for _, key in SERVICES]
    svcs = {s["serviceName"]: s for s in ecs.describe_services(cluster=cluster, services=names)["services"]}
    now = dt.datetime.now(dt.timezone.utc)
    for short, key in SERVICES:
        name = get(key)
        s = svcs.get(name, {})
        print(f"  {short:<11} 希望 {s.get('desiredCount', '?')}・実行中 {s.get('runningCount', '?')}・起動中 {s.get('pendingCount', '?')}")
        arns = ecs.list_tasks(cluster=cluster, serviceName=name).get("taskArns", [])
        if not arns:
            continue
        for t in ecs.describe_tasks(cluster=cluster, tasks=arns)["tasks"]:
            started = t.get("startedAt")
            age = f"{int((now - started).total_seconds() // 60)} 分前に起動" if started else "起動前"
            app = next((c for c in t.get("containers", []) if c["name"] == "app"), {})
            print(f"    - {t['taskArn'].rsplit('/', 1)[-1][:8]}  {t.get('availabilityZone', '?'):<16} "
                  f"{t['lastStatus']:<9} ヘルス: {app.get('healthStatus', '-'):<9} {age}")
    # 最近のサービスのイベント（タスクの入れ替えなど）を 3 つ
    events = []
    for s in svcs.values():
        events += [(e["createdAt"], s["serviceName"], e["message"]) for e in s.get("events", [])[:3]]
    if events:
        print("  最近の出来事:")
        for at, svc, msg in sorted(events, reverse=True)[:4]:
            print(f"    {at.astimezone().strftime('%H:%M:%S')}  {msg[:110]}")


def show_alarms() -> None:
    names = get("AlarmNames").split(",") + [get("GuardAlarmName")]
    res = cloudwatch.describe_alarms(AlarmNames=names)
    print("■ アラーム")
    for a in res.get("MetricAlarms", []):
        print(f"  {a['AlarmName']:<34} {STATE_JA.get(a['StateValue'], a['StateValue'])}")


def show_switches() -> None:
    faults = json.loads(ssm.get_parameter(Name=get("FaultsParamName"))["Parameter"]["Value"])
    res = json.loads(ssm.get_parameter(Name=get("ResilienceParamName"))["Parameter"]["Value"])
    broken = []
    for svc, values in faults.items():
        for k, v in values.items():
            if (k == "db_pool_size" and v != 10) or (k != "db_pool_size" and v not in (0, 0.0, False)):
                broken.append(f"{svc}.{k}={v}")
    print(f"■ スイッチ  改善モード: {res.get('mode', '?')}  ／  壊すスイッチ: {'入っている' if broken else 'なし'}")


def show_experiments() -> None:
    ids = {get(k) for k in ("ExperimentCpu", "ExperimentLatency", "ExperimentStopTask", "ExperimentAz")}
    running = []
    for page in fis.get_paginator("list_experiments").paginate():
        running += [e for e in page.get("experiments", [])
                    if e.get("experimentTemplateId") in ids and e["state"]["status"] in ("pending", "initiating", "running", "stopping")]
    print(f"■ FIS の実験: {'動いている ' + ', '.join(e['id'] for e in running) if running else 'なし'}")


def show_all() -> None:
    print(time.strftime("%H:%M:%S"))
    show_tasks()
    show_alarms()
    show_switches()
    show_experiments()


def main() -> None:
    parser = argparse.ArgumentParser(description="お店の様子をまとめて見る")
    parser.add_argument("--watch", action="store_true")
    args = parser.parse_args()
    if not args.watch:
        show_all()
        return
    try:
        while True:
            show_all()
            print("-" * 60)
            time.sleep(10)
    except KeyboardInterrupt:
        print("止めました")


if __name__ == "__main__":
    main()
