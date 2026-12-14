"""最新の学習済みモデルを、SageMaker の「サーバーレス推論」エンドポイントとして公開する。

使い方:
    python deploy_endpoint.py                 # メモリ 2048 MB・同時実行 2 で作成（作り直しにも使える）
    python deploy_endpoint.py --memory 3072

サーバーレス推論は、呼ばれていない間はインスタンスの料金がかからない（呼ばれた時間とデータ量で課金）。
その代わり、しばらく呼ばれないと次の 1 回目が遅くなる（コールドスタート）。
"""

import argparse
import sys
from datetime import datetime

from common import NAME_PREFIX, session, stack_outputs


def latest_completed_job(sm):
    jobs = sm.list_training_jobs(
        NameContains=NAME_PREFIX, StatusEquals="Completed", SortBy="CreationTime", SortOrder="Descending", MaxResults=1
    )["TrainingJobSummaries"]
    if not jobs:
        sys.exit("完了した学習ジョブがありません。先に python train_model.py を実行してください。")
    return sm.describe_training_job(TrainingJobName=jobs[0]["TrainingJobName"])


def main():
    parser = argparse.ArgumentParser(description="サーバーレス推論エンドポイントを作成・更新します")
    parser.add_argument("--memory", type=int, default=2048, choices=[1024, 2048, 3072, 4096, 5120, 6144])
    parser.add_argument("--max-concurrency", type=int, default=2, help="同時に処理できるリクエスト数（既定: 2）")
    args = parser.parse_args()

    s = session()
    outputs = stack_outputs(s)
    endpoint_name, role_arn = outputs["EndpointName"], outputs["SageMakerRoleArn"]
    sm = s.client("sagemaker")

    job = latest_completed_job(sm)
    suffix = datetime.now().strftime("%Y%m%d-%H%M%S")
    model_name = f"{NAME_PREFIX}-model-{suffix}"
    config_name = f"{NAME_PREFIX}-config-{suffix}"

    # 1. モデル = 「学習済みの重み (S3)」+「推論用のコンテナ」+「実行ロール」
    print(f"1/3 モデル {model_name} を作成しています（学習ジョブ: {job['TrainingJobName']}）")
    sm.create_model(
        ModelName=model_name,
        ExecutionRoleArn=role_arn,
        PrimaryContainer={
            "Image": job["AlgorithmSpecification"]["TrainingImage"],  # RCF は学習と推論で同じイメージ
            "ModelDataUrl": job["ModelArtifacts"]["S3ModelArtifacts"],
        },
    )

    # 2. エンドポイント設定 = 「どのモデルを、どんな形で動かすか」。ここでサーバーレスを指定する
    print(f"2/3 エンドポイント設定 {config_name} を作成しています（サーバーレス: {args.memory} MB）")
    sm.create_endpoint_config(
        EndpointConfigName=config_name,
        ProductionVariants=[
            {
                "VariantName": "AllTraffic",
                "ModelName": model_name,
                "ServerlessConfig": {"MemorySizeInMB": args.memory, "MaxConcurrency": args.max_concurrency},
            }
        ],
    )

    # 3. エンドポイント = 「呼び出し口」。名前は固定（Lambda の scorer がこの名前で呼ぶ）
    try:
        sm.describe_endpoint(EndpointName=endpoint_name)
        print(f"3/3 既存のエンドポイント {endpoint_name} を新しい設定に切り替えています...")
        sm.update_endpoint(EndpointName=endpoint_name, EndpointConfigName=config_name)
    except sm.exceptions.ClientError:
        print(f"3/3 エンドポイント {endpoint_name} を作成しています...")
        sm.create_endpoint(EndpointName=endpoint_name, EndpointConfigName=config_name)

    print("    InService になるまで数分待ちます...")
    sm.get_waiter("endpoint_in_service").wait(
        EndpointName=endpoint_name, WaiterConfig={"Delay": 30, "MaxAttempts": 40}
    )
    print()
    print(f"エンドポイント {endpoint_name} が使えるようになりました！")
    print("次は: python evaluate_endpoint.py")


if __name__ == "__main__":
    main()
