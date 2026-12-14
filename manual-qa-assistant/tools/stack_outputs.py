"""CloudFormation のスタック ManualQaStack の出力（Outputs）を読み込む小さなヘルパー"""

import os

import boto3

STACK_NAME = "ManualQaStack"
REGION = os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION") or "ap-northeast-1"


def get_outputs():
    """{"ApiUrl": "...", "KnowledgeBaseId": "...", ...} の形で返す"""
    cfn = boto3.client("cloudformation", region_name=REGION)
    try:
        stack = cfn.describe_stacks(StackName=STACK_NAME)["Stacks"][0]
    except cfn.exceptions.ClientError as err:
        raise SystemExit(f"スタック {STACK_NAME} が見つかりません（{REGION}）。03 章のデプロイが済んでいるか確認してください: {err}")
    return {o["OutputKey"]: o["OutputValue"] for o in stack.get("Outputs", [])}
