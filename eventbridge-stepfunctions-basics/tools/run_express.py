"""Express ワークフローを同期で実行し、結果をその場で受け取る（05 章）。

使い方:
  python run_express.py
"""
import argparse
import json
from pathlib import Path

import boto3

from flow_common import find_state_machine

INPUT = Path(__file__).resolve().parent.parent / "events" / "input-large.json"


def main() -> None:
    p = argparse.ArgumentParser(description="Express ワークフローを同期で実行する")
    p.add_argument("--state-machine", default="komorebi-express-test")
    p.add_argument("--region", default="ap-northeast-1")
    args = p.parse_args()
    sfn = boto3.client("stepfunctions", region_name=args.region)
    res = sfn.start_sync_execution(
        stateMachineArn=find_state_machine(sfn, args.state_machine), input=INPUT.read_text(encoding="utf-8"))
    print(f"状態: {res['status']}")
    if "output" in res:
        print("結果:", json.dumps(json.loads(res["output"]), ensure_ascii=False))
    else:
        print("エラー:", res.get("error"), res.get("cause"))
    b = res.get("billingDetails", {})
    print(f"課金の対象: {b.get('billedDurationInMilliseconds')} ミリ秒・{b.get('billedMemoryUsedInMB')} MB")


if __name__ == "__main__":
    main()
