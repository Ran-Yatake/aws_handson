"""CloudFormation のスタックの出力（SiteUrl など）を読み込む。"""
import functools

import boto3

STACK_NAME = "ServerlessAuthAppStack"
REGION = "ap-northeast-1"


@functools.lru_cache(maxsize=1)
def outputs() -> dict:
    cfn = boto3.client("cloudformation", region_name=REGION)
    stack = cfn.describe_stacks(StackName=STACK_NAME)["Stacks"][0]
    return {o["OutputKey"]: o["OutputValue"] for o in stack.get("Outputs", [])}


def get(key: str) -> str:
    try:
        return outputs()[key]
    except KeyError:
        raise SystemExit(f"スタックの出力に {key} がありません。03 章の cdk deploy が終わっているか確認してください。")


if __name__ == "__main__":
    for k, v in sorted(outputs().items()):
        print(f"{k:20} {v}")
