"""SageMaker の組み込みアルゴリズム Random Cut Forest (RCF) で、異常検知モデルを学習する。

使い方:
    python train_model.py                          # ml.m5.large 1 台で学習（5〜10 分）
    python train_model.py --instance-type ml.c5.xlarge

学習ジョブは「終わったら自動で止まる」ので、放置しても課金は続かない（課金は学習している秒数分）。
"""

import argparse
import sys
import time
from datetime import datetime

from common import NAME_PREFIX, session, stack_outputs

# RCF のコンテナイメージが置かれている、リージョンごとの AWS のアカウント
# 出典: SageMaker の「Docker Registry Paths and Example Code」(Asia Pacific (Tokyo))
RCF_REGISTRY = {
    "ap-northeast-1": "351501993468",
}


def main():
    parser = argparse.ArgumentParser(description="RCF の学習ジョブを起動します")
    parser.add_argument("--instance-type", default="ml.m5.large", help="学習に使うインスタンス（既定: ml.m5.large）")
    parser.add_argument("--num-trees", type=int, default=50, help="森の木の数（既定: 50）")
    parser.add_argument("--samples-per-tree", type=int, default=256, help="1 本の木に使うデータ数（既定: 256）")
    parser.add_argument("--image-uri", default=None, help="東京以外のリージョンで使うときに、RCF のイメージ URI を指定する")
    args = parser.parse_args()

    s = session()
    outputs = stack_outputs(s)
    bucket, role_arn = outputs["MlBucketName"], outputs["SageMakerRoleArn"]

    if args.image_uri:
        image = args.image_uri
    elif s.region_name in RCF_REGISTRY:
        image = f"{RCF_REGISTRY[s.region_name]}.dkr.ecr.{s.region_name}.amazonaws.com/randomcutforest:1"
    else:
        sys.exit("このリージョンの RCF のイメージ URI が分かりません。公式ドキュメントで調べて --image-uri で指定してください。")

    job_name = f"{NAME_PREFIX}-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    sm = s.client("sagemaker")
    sm.create_training_job(
        TrainingJobName=job_name,
        RoleArn=role_arn,
        AlgorithmSpecification={"TrainingImage": image, "TrainingInputMode": "File"},
        HyperParameters={
            "feature_dim": "3",  # 特徴量の数（温度・振動・電流）
            "num_trees": str(args.num_trees),
            "num_samples_per_tree": str(args.samples_per_tree),
        },
        InputDataConfig=[
            {
                "ChannelName": "train",
                "DataSource": {
                    "S3DataSource": {
                        "S3DataType": "S3Prefix",
                        "S3Uri": f"s3://{bucket}/rcf/train/",
                        "S3DataDistributionType": "ShardedByS3Key",  # RCF の学習データはこの指定が必要
                    }
                },
                "ContentType": "text/csv;label_size=0",  # ラベル（正解）の列は無い
            }
        ],
        OutputDataConfig={"S3OutputPath": f"s3://{bucket}/rcf/output/"},
        ResourceConfig={"InstanceType": args.instance_type, "InstanceCount": 1, "VolumeSizeInGB": 5},
        StoppingCondition={"MaxRuntimeInSeconds": 1800},  # 30 分で強制終了（課金の上限）
    )
    print(f"学習ジョブ {job_name} を起動しました（{args.instance_type}）。完了まで 5〜10 分ほど待ちます...")

    started = time.time()
    while True:
        job = sm.describe_training_job(TrainingJobName=job_name)
        status, secondary = job["TrainingJobStatus"], job.get("SecondaryStatus", "")
        print(f"  [{int(time.time() - started):4d} 秒] {status} / {secondary}")
        if status in ("Completed", "Failed", "Stopped"):
            break
        time.sleep(30)

    if status != "Completed":
        sys.exit(f"学習に失敗しました: {job.get('FailureReason', status)}")
    print()
    print("学習が完了しました！")
    print(f"  モデル     : {job['ModelArtifacts']['S3ModelArtifacts']}")
    print(f"  課金対象の秒数: {job.get('BillableTimeInSeconds')} 秒")
    print("次は: python deploy_endpoint.py")


if __name__ == "__main__":
    main()
