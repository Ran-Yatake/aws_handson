"""同じ画像のイベントで、ワークフローをもう一度起動する（07 章。冪等性の確認）。

S3 → EventBridge のイベントは「少なくとも 1 回」届く決まりで、まれに 2 回届くことがある。
ここでは、前回の実行の入力（S3 のイベント）をそのまま使って、もう一度起動してみる。

    python replay.py <imageId>

2 回目の実行は ClaimImage の条件付き書き込みで止まり、AlreadyHandled（成功）で終わるはず。
"""
import argparse
import time

import boto3

import stack_outputs


def main() -> None:
    parser = argparse.ArgumentParser(description="同じ入力でワークフローを再実行する")
    parser.add_argument("image_id")
    args = parser.parse_args()

    region = stack_outputs.REGION
    table = boto3.resource("dynamodb", region_name=region).Table(stack_outputs.get("TableName"))
    item = table.get_item(Key={"pk": f"IMG#{args.image_id}", "sk": "META"}).get("Item")
    if not item or not item.get("executionArn"):
        raise SystemExit("この画像の実行が見つかりません（まだ処理が始まっていない可能性があります）。")

    sfn = boto3.client("stepfunctions", region_name=region)
    first = sfn.describe_execution(executionArn=item["executionArn"])
    print(f"1 回目の実行: {first['name']}  状態={first['status']}")

    second = sfn.start_execution(stateMachineArn=stack_outputs.get("StateMachineArn"), input=first["input"])
    print(f"同じ入力で 2 回目を起動しました: {second['executionArn'].rsplit(':', 1)[-1]}")
    for _ in range(30):
        time.sleep(2)
        d = sfn.describe_execution(executionArn=second["executionArn"])
        if d["status"] != "RUNNING":
            break
    # 最後に通った状態の名前を、実行履歴から探す
    events = sfn.get_execution_history(executionArn=second["executionArn"], reverseOrder=True, maxResults=20)["events"]
    entered = [e["stateEnteredEventDetails"]["name"] for e in events if "stateEnteredEventDetails" in e]
    print(f"2 回目の状態={d['status']}  最後に通った状態={entered[0] if entered else '?'}")
    print(f"画像の状態は変わっていません: status={table.get_item(Key={'pk': f'IMG#{args.image_id}', 'sk': 'META'})['Item']['status']}")


if __name__ == "__main__":
    main()
