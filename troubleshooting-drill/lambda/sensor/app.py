"""ゆきうさぎアイス：冷凍庫の温度計の代わり。{"temp": -20} の温度を CloudWatch に送る"""
import json
import os

import boto3

cloudwatch = boto3.client("cloudwatch")


def handler(event, context):
    temp = float((event or {}).get("temp", -20))
    dimensions = {"Shop": os.environ["SHOP"], "Freezer": os.environ["FREEZER"]}
    cloudwatch.put_metric_data(
        Namespace=os.environ["NAMESPACE"],
        MetricData=[
            {
                "MetricName": "Temperature",
                "Dimensions": [{"Name": k, "Value": v} for k, v in dimensions.items()],
                "Value": temp,
            }
        ],
    )
    print(json.dumps({"level": "INFO", "message": "温度を送信", "temp": temp, **dimensions}, ensure_ascii=False))
    return {"sent": temp}
