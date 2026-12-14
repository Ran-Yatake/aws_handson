"""CloudFormation のスタックの出力（練習用のリソースの ID など）を読み込む共通の部品。

    python stack_outputs.py          # 出力を一覧で表示する
"""
import functools
import os

import boto3
from botocore.exceptions import ClientError

STACK_NAME = "SecurityAutoRemediationStack"
REGION = os.environ.get("DRILL_REGION", "ap-northeast-1")
TAG_KEY, TAG_VALUE = "Project", "security-auto-remediation"


@functools.lru_cache(maxsize=1)
def outputs() -> dict:
    cfn = boto3.client("cloudformation", region_name=REGION)
    try:
        stack = cfn.describe_stacks(StackName=STACK_NAME)["Stacks"][0]
    except ClientError as e:
        raise SystemExit(f"スタック {STACK_NAME} が見つかりません（{e.response['Error']['Code']}）。03 章の cdk deploy が終わっているか確認してください。")
    return {o["OutputKey"]: o["OutputValue"] for o in stack.get("Outputs", [])}


def get(key: str) -> str:
    try:
        return outputs()[key]
    except KeyError:
        raise SystemExit(f"スタックの出力に {key} がありません。03 章の cdk deploy が終わっているか確認してください。")


def tags_to_dict(tags) -> dict:
    return {t.get("Key"): t.get("Value") for t in (tags or [])}


def is_owned(tags: dict) -> bool:
    """教材のリソース（Project=security-auto-remediation のタグ付き）かどうか。"""
    return tags.get(TAG_KEY) == TAG_VALUE


if __name__ == "__main__":
    for k, v in sorted(outputs().items()):
        print(f"{k:28} {v}")
