"""AWS FIS の実験を、始める・様子を見る・止める。

    python experiment.py list                 # 実験テンプレートの一覧
    python experiment.py start cpu            # 実験を始める（cpu / latency / stop-task / az）
    python experiment.py status               # 最近の実験と、その状態
    python experiment.py watch                # 動いている実験の様子を 10 秒ごとに表示する
    python experiment.py stop                 # 動いている実験をすべて止める（元に戻す）

始める前に、次を確かめます（安全のため）。
- 停止条件のアラーム（chaos-drill-fis-guard）が OK であること
- ほかの実験が動いていないこと
"""
import argparse
import sys
import time
import uuid

import boto3

from stack_outputs import REGION, get

fis = boto3.client("fis", region_name=REGION)
cloudwatch = boto3.client("cloudwatch", region_name=REGION)

EXPERIMENTS = {
    "cpu": ("ExperimentCpu", "storefront のすべてのタスクの CPU に 5 分間 負荷をかける"),
    "latency": ("ExperimentLatency", "inventory → DynamoDB の通信を 5 分間 800 ミリ秒 遅くする"),
    "stop-task": ("ExperimentStopTask", "orders のタスクを 1 つ止める"),
    "az": ("ExperimentAz", "1 つ目の AZ のタスクのサブネットを 5 分間 ネットワークから切り離す"),
}
STATUS_JA = {
    "pending": "準備中", "initiating": "開始中", "running": "実行中", "completed": "完了",
    "stopping": "停止中", "stopped": "停止（途中で止めた）", "failed": "失敗", "cancelled": "取り消し",
}
ACTIVE = ("pending", "initiating", "running", "stopping")


def template_ids() -> dict:
    return {name: get(key) for name, (key, _) in EXPERIMENTS.items()}


def recent(limit: int = 10) -> list[dict]:
    ids = set(template_ids().values())
    out = []
    for page in fis.get_paginator("list_experiments").paginate():
        out += [e for e in page.get("experiments", []) if e.get("experimentTemplateId") in ids]
    out.sort(key=lambda e: e.get("creationTime"), reverse=True)
    return out[:limit]


def name_of(template_id: str) -> str:
    return next((n for n, t in template_ids().items() if t == template_id), template_id)


def show_one(exp_id: str) -> str:
    e = fis.get_experiment(id=exp_id)["experiment"]
    st = e["state"]["status"]
    started = e.get("startTime")
    print(f"■ {name_of(e['experimentTemplateId'])}  {exp_id}  {STATUS_JA.get(st, st)}"
          f"  開始 {started.astimezone().strftime('%H:%M:%S') if started else '-'}")
    if e["state"].get("reason"):
        print(f"  理由: {e['state']['reason']}")
    for name, a in e.get("actions", {}).items():
        ast = a.get("state", {})
        print(f"  アクション {name:<10} {a['actionId']:<32} {ast.get('status', '-')}  {ast.get('reason', '')}")
    for name, t in e.get("targets", {}).items():
        print(f"  対象 {name}: {t.get('resourceType')} / {t.get('selectionMode')}")
    return st


def guard_state() -> str:
    res = cloudwatch.describe_alarms(AlarmNames=[get("GuardAlarmName")])
    alarms = res.get("MetricAlarms", [])
    return alarms[0]["StateValue"] if alarms else "UNKNOWN"


def main() -> None:
    parser = argparse.ArgumentParser(description="AWS FIS の実験を操作する")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    p = sub.add_parser("start")
    p.add_argument("name", choices=sorted(EXPERIMENTS))
    p.add_argument("--yes", action="store_true", help="確認をとばす")
    sub.add_parser("status")
    sub.add_parser("watch")
    sub.add_parser("stop")
    args = parser.parse_args()

    if args.cmd == "list":
        for name, (key, desc) in EXPERIMENTS.items():
            print(f"  {name:<10} {get(key):<24} {desc}")
        return

    if args.cmd == "start":
        running = [e for e in recent() if e["state"]["status"] in ACTIVE]
        if running:
            raise SystemExit(f"ほかの実験が動いています: {running[0]['id']}（終わるまで待つか、stop で止めてください）")
        guard = guard_state()
        if guard != "OK":
            print(f"停止条件のアラーム {get('GuardAlarmName')} が {guard} です。", end="")
            if guard == "ALARM":
                raise SystemExit("ALARM のままでは FIS は実験を始めません。お店が回復するまで待ってください。")
            print("（INSUFFICIENT_DATA はデータがまだないだけなので、始められます）")
        print(f"実験「{args.name}」: {EXPERIMENTS[args.name][1]}")
        print("※ この教材で作った、自分の学習用アカウントのリソースだけが対象です。")
        if not args.yes and input("始めますか？ (y/N) ").strip().lower() != "y":
            print("やめました")
            return
        res = fis.start_experiment(
            clientToken=str(uuid.uuid4()),
            experimentTemplateId=template_ids()[args.name],
            tags={"Name": f"chaos-drill-{args.name}"},
        )
        exp_id = res["experiment"]["id"]
        print(f"始めました: {exp_id}（様子は python experiment.py watch）")
        return

    if args.cmd == "status":
        exps = recent()
        if not exps:
            print("まだ実験はありません")
        for e in exps:
            st = e["state"]["status"]
            t = e.get("creationTime")
            print(f"  {t.astimezone().strftime('%m/%d %H:%M:%S') if t else '-'}  {name_of(e['experimentTemplateId']):<10} "
                  f"{e['id']}  {STATUS_JA.get(st, st)}  {e['state'].get('reason', '')}")
        return

    if args.cmd == "watch":
        try:
            while True:
                exps = [e for e in recent(3) if e["state"]["status"] in ACTIVE]
                print(time.strftime("%H:%M:%S"), f"停止条件のアラーム: {guard_state()}")
                if not exps:
                    print("  動いている実験はありません")
                for e in exps:
                    show_one(e["id"])
                time.sleep(10)
        except KeyboardInterrupt:
            print("止めました（実験そのものは止まっていません。止めるときは stop）")
        return

    if args.cmd == "stop":
        exps = [e for e in recent() if e["state"]["status"] in ("pending", "initiating", "running")]
        if not exps:
            print("動いている実験はありません")
        for e in exps:
            fis.stop_experiment(id=e["id"])
            print(f"止めました: {e['id']}（元に戻すまで、数十秒かかることがあります）")
        return


if __name__ == "__main__":
    sys.exit(main())
