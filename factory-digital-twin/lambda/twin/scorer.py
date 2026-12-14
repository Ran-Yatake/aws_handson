"""IoT ルールから届いたテレメトリー 1 件の「異常スコア」を計算して書き込む。

処理の流れ（IoT ルールから 1 メッセージごとに呼ばれる）:
  1. 設備ごとの基準値（平常時の平均とばらつき）で、温度・振動・電流を標準化する
  2. SageMaker のサーバーレス推論エンドポイント（Random Cut Forest）でスコアを計算する
  3. スコアを SiteWise の測定値 anomaly_score に書き込む（3D ビューや変換・メトリクスで使う）
  4. スコアを CloudWatch のカスタムメトリクスにも送る（アラーム → SNS で通知）

エンドポイントがまだ無い（05 章の前）ときは、何もせずに終わる。
"""

import json
import os
import time

import boto3
from botocore.exceptions import ClientError

ENDPOINT_NAME = os.environ["ENDPOINT_NAME"]
BASELINES = json.loads(os.environ["BASELINES"])
ALIAS_PREFIX = os.environ["ALIAS_PREFIX"]
METRIC_NAMESPACE = os.environ["METRIC_NAMESPACE"]
FEATURES = ("temperature", "vibration", "current")
RETRY_AFTER_SEC = 60  # エンドポイントが無いとき、次に試すまでの秒数

sagemaker_runtime = boto3.client("sagemaker-runtime")
sitewise = boto3.client("iotsitewise")
cloudwatch = boto3.client("cloudwatch")
endpoint_missing_until = 0.0  # ウォームスタートの間だけ覚えておく


def to_features(message, baseline):
    """平常時の平均を 0、ばらつき（標準偏差）を 1 とした値に直す（標準化 / z スコア）。"""
    return [
        (float(message[name]) - baseline["nominal"][name]) / baseline["sigma"][name]
        for name in FEATURES
    ]


def handler(event, context):
    global endpoint_missing_until
    equipment_id = event.get("equipmentId")
    baseline = BASELINES.get(equipment_id)
    if baseline is None:
        print(f"未登録の設備のため無視します: {equipment_id}")
        return {"skipped": "unknown equipment"}

    if time.time() < endpoint_missing_until:
        return {"skipped": "endpoint not ready"}

    # 1. 標準化
    features = to_features(event, baseline)

    # 2. 推論（CSV で 1 行送ると、JSON で {"scores": [{"score": 1.23}]} が返る）
    try:
        response = sagemaker_runtime.invoke_endpoint(
            EndpointName=ENDPOINT_NAME,
            ContentType="text/csv",
            Accept="application/json",
            Body=",".join(f"{v:.4f}" for v in features),
        )
    except ClientError as e:
        code = e.response["Error"]["Code"]
        message = e.response["Error"]["Message"]
        if code == "ValidationException" and "not found" in message.lower():
            print(f"エンドポイント {ENDPOINT_NAME} がまだありません（06 章で作成します）。{RETRY_AFTER_SEC} 秒後に再確認します。")
            endpoint_missing_until = time.time() + RETRY_AFTER_SEC
            return {"skipped": "endpoint not found"}
        raise  # それ以外のエラーは、IoT ルールのエラーとして記録させる

    score = float(json.loads(response["Body"].read())["scores"][0]["score"])
    ts_ms = int(event.get("ts", time.time() * 1000))
    injected = event.get("injected", "none")
    print(f"{equipment_id}: score={score:.3f} features={[round(v, 2) for v in features]} injected={injected}")

    # 3. SiteWise に書き込む（エイリアス = 住所で指定）
    result = sitewise.batch_put_asset_property_value(
        entries=[
            {
                "entryId": "score",
                "propertyAlias": f"{ALIAS_PREFIX}/{equipment_id}/anomaly_score",
                "propertyValues": [
                    {
                        "value": {"doubleValue": score},
                        "timestamp": {"timeInSeconds": ts_ms // 1000, "offsetInNanos": (ts_ms % 1000) * 1_000_000},
                        "quality": "GOOD",
                    }
                ],
            }
        ]
    )
    if result.get("errorEntries"):
        print(f"! SiteWise への書き込みに失敗しました: {result['errorEntries']}")

    # 4. CloudWatch のカスタムメトリクス（アラームの材料）
    cloudwatch.put_metric_data(
        Namespace=METRIC_NAMESPACE,
        MetricData=[
            {
                "MetricName": "AnomalyScore",
                "Dimensions": [{"Name": "EquipmentId", "Value": equipment_id}],
                "Timestamp": ts_ms / 1000,
                "Value": score,
            }
        ],
    )
    return {"equipmentId": equipment_id, "score": score}
