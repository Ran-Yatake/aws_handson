"""CloudFormation のスタックの出力（03 章の cdk deploy の Outputs）を読む共通の部品。

    python stack_outputs.py          # 出力を一覧で表示する
"""
import os
import sys

import boto3

STACK_NAME = "AiContactCenterStack"
REGION = os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION") or "ap-northeast-1"


def session():
    return boto3.Session(region_name=REGION)


def outputs():
    """出力を {名前: 値} の辞書で返す。スタックがなければ終了する"""
    cfn = session().client("cloudformation")
    try:
        stack = cfn.describe_stacks(StackName=STACK_NAME)["Stacks"][0]
    except Exception as e:
        sys.exit(f"スタック {STACK_NAME} が見つかりません（{REGION}）。03 章の cdk deploy は済んでいますか？\n{e}")
    return {o["OutputKey"]: o["OutputValue"] for o in stack.get("Outputs", [])}


if __name__ == "__main__":
    for key, value in sorted(outputs().items()):
        print(f"{key:22} {value}")
