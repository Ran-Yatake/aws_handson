"""CloudFormation のスタック GameMatchmakingStack の出力（Outputs）を読み込む小さなヘルパー"""

import os

import boto3

STACK_NAME = "GameMatchmakingStack"
REGION = os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION") or "ap-northeast-1"

_cache = {}


def get_outputs():
    """{"ApiUrl": "...", "FleetId": "...", ...} の形で返す"""
    if _cache:
        return _cache
    cfn = boto3.client("cloudformation", region_name=REGION)
    try:
        stack = cfn.describe_stacks(StackName=STACK_NAME)["Stacks"][0]
    except cfn.exceptions.ClientError as err:
        raise SystemExit(f"スタック {STACK_NAME} が見つかりません（{REGION}）。03 章のデプロイが済んでいるか確認してください: {err}")
    _cache.update({o["OutputKey"]: o["OutputValue"] for o in stack.get("Outputs", [])})
    return _cache
