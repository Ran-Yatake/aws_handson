"""deploy_endpoint.py で作った SageMaker のリソースを削除する（08 章）。

CDK の外で作ったものなので、`npx cdk destroy` では消えない。必ずこのスクリプトで消すこと。
  - エンドポイント        factory-twin-rcf
  - エンドポイント設定    factory-twin-rcf-config-*
  - モデル                factory-twin-rcf-model-*

学習ジョブの「記録」は削除できないが、終了済みなら料金はかからない。
学習データとモデルのファイル（S3）は、cdk destroy でバケットごと削除される。
"""

import argparse

from common import NAME_PREFIX, session


def main():
    parser = argparse.ArgumentParser(description="SageMaker のエンドポイント・設定・モデルを削除します")
    parser.add_argument("--endpoint", default=NAME_PREFIX, help=f"エンドポイント名（既定: {NAME_PREFIX}）")
    args = parser.parse_args()

    sm = session().client("sagemaker")

    print(f"1/3 エンドポイント {args.endpoint} を削除しています...")
    try:
        sm.delete_endpoint(EndpointName=args.endpoint)
        sm.get_waiter("endpoint_deleted").wait(EndpointName=args.endpoint, WaiterConfig={"Delay": 15, "MaxAttempts": 40})
        print("    削除しました")
    except sm.exceptions.ClientError as e:
        print(f"    ありませんでした（{e.response['Error']['Message']}）")

    print("2/3 エンドポイント設定を削除しています...")
    for page in sm.get_paginator("list_endpoint_configs").paginate(NameContains=NAME_PREFIX):
        for config in page["EndpointConfigs"]:
            sm.delete_endpoint_config(EndpointConfigName=config["EndpointConfigName"])
            print(f"    {config['EndpointConfigName']}")

    print("3/3 モデルを削除しています...")
    for page in sm.get_paginator("list_models").paginate(NameContains=NAME_PREFIX):
        for model in page["Models"]:
            sm.delete_model(ModelName=model["ModelName"])
            print(f"    {model['ModelName']}")

    print()
    print("SageMaker の後片付けが完了しました。")
    print("学習中のジョブが残っていないかは、次のコマンドで確認できます:")
    print(f"  aws sagemaker list-training-jobs --name-contains {NAME_PREFIX} --status-equals InProgress")


if __name__ == "__main__":
    main()
