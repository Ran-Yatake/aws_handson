"""ステートマシンの実行の様子を見る（読むだけ）。

使い方（例）:
  python flow_status.py                              # 最近の実行 10 件
  python flow_status.py --detail KR-1003             # その依頼の、いちばん新しい実行の流れ
  python flow_status.py --state-machine eventbridge-stepfunctions-basics-request-flow   # CDK 版
"""
import argparse
import sys

import boto3

from flow_common import execution_input, find_state_machine, history

STATUS = {"RUNNING": "実行中", "SUCCEEDED": "成功", "FAILED": "失敗", "TIMED_OUT": "時間切れ", "ABORTED": "中止",
          "PENDING_REDRIVE": "リドライブ待ち"}


def show_detail(events: list[dict]) -> None:
    start = events[0]["timestamp"]
    for e in events:
        sec = (e["timestamp"] - start).total_seconds()
        kind = e["type"]
        if kind.endswith("StateEntered"):
            print(f"  {sec:7.1f} 秒  → {e['stateEnteredEventDetails']['name']}")
        elif kind in ("TaskFailed", "TaskTimedOut", "TaskSubmitFailed"):
            key = kind[0].lower() + kind[1:] + "EventDetails"
            d = e.get(key, {})
            print(f"  {sec:7.1f} 秒      ✕ {kind}: {d.get('error')}  {(d.get('cause') or '')[:80]}")
        elif kind == "ExecutionRedriven":
            print(f"  {sec:7.1f} 秒  ↻ リドライブ（失敗したところからやり直し）")
        elif kind.startswith("Execution") and kind != "ExecutionStarted":
            print(f"  {sec:7.1f} 秒  ■ {kind}")


def main() -> None:
    p = argparse.ArgumentParser(description="ステートマシンの実行の様子を見る（読むだけ）")
    p.add_argument("--state-machine", default="komorebi-request-flow")
    p.add_argument("--detail", metavar="依頼番号", help="この依頼の、いちばん新しい実行の流れを見る")
    p.add_argument("--max", type=int, default=10, help="表示する件数（1〜100）")
    p.add_argument("--region", default="ap-northeast-1")
    args = p.parse_args()
    sfn = boto3.client("stepfunctions", region_name=args.region)
    arn = find_state_machine(sfn, args.state_machine)
    limit = 100 if args.detail else max(1, min(args.max, 100))
    runs = sfn.list_executions(stateMachineArn=arn, maxResults=limit)["executions"]  # 新しい順

    for ex in runs:
        req = execution_input(sfn, ex["executionArn"])
        rid = str(req.get("request_id", "-"))
        if args.detail and rid != args.detail:
            continue
        took = f"{(ex['stopDate'] - ex['startDate']).total_seconds():.1f} 秒" if "stopDate" in ex else "-"
        print(f"{ex['startDate']:%m/%d %H:%M:%S}  {STATUS.get(ex['status'], ex['status'])}  {rid}  {took}")
        if args.detail:
            show_detail(history(sfn, ex["executionArn"]))
            return
    if args.detail:
        sys.exit(f"最近の {limit} 件の中に、{args.detail} の実行は見つかりませんでした")
    if not runs:
        print("実行はまだありません。")


if __name__ == "__main__":
    main()
