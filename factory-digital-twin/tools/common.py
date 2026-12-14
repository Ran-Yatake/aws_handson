"""tools/ のスクリプトで共通に使う小さなヘルパー。"""

import pathlib
import sys

import boto3

TOOLS_DIR = pathlib.Path(__file__).resolve().parent
DATA_DIR = TOOLS_DIR / "data"
STACK_NAME = "FactoryTwinStack"
NAME_PREFIX = "factory-twin-rcf"  # 学習ジョブ・モデル・エンドポイント設定の名前の先頭

# device/factory_model.py を読み込めるようにする（シミュレーターと同じモデルでデータを作るため）
sys.path.insert(0, str(TOOLS_DIR.parent / "device"))


def session():
    s = boto3.session.Session()
    if not s.region_name:
        sys.exit("リージョンが設定されていません。aws configure set region ap-northeast-1 を実行してください。")
    return s


def stack_outputs(s):
    """CDK でデプロイしたスタックの Outputs を {キー: 値} で返す。"""
    cfn = s.client("cloudformation")
    try:
        stack = cfn.describe_stacks(StackName=STACK_NAME)["Stacks"][0]
    except cfn.exceptions.ClientError:
        sys.exit(f"スタック {STACK_NAME} が見つかりません。03 章の npx cdk deploy を先に実行してください。")
    return {o["OutputKey"]: o["OutputValue"] for o in stack.get("Outputs", [])}
