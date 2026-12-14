"""3D ビュー（dashboard/index.html）用の API。SiteWise から最新値と履歴を読み出す。

  GET /status                               … ラインと全設備の最新値
  GET /history?equipment=press-01&minutes=30 … 1 台分の振動と異常スコアの履歴
"""

import json
import os
import time

import boto3

LINE_ASSET_ID = os.environ["LINE_ASSET_ID"]
EQUIPMENT_ASSETS = json.loads(os.environ["EQUIPMENT_ASSETS"])  # {"press-01": "アセット ID", ...}
FACTORY = json.loads(os.environ["FACTORY"])
ANOMALY_THRESHOLD = float(os.environ["ANOMALY_THRESHOLD"])
EQUIPMENT_FIELDS = (
    "temperature", "vibration", "current", "anomaly_score",
    "power_kw", "anomaly_flag", "temperature_avg_5m", "vibration_max_5m", "anomaly_count_5m",
    "anomaly_threshold",
)
LINE_FIELDS = ("line_vibration_max_5m", "line_anomaly_count_5m")
HISTORY_FIELDS = ("vibration", "anomaly_score")

sitewise = boto3.client("iotsitewise")
property_ids = {}  # {アセット ID: {プロパティ名: プロパティ ID}}（ウォームスタートの間はキャッシュ）


def handler(event, context):
    path = event.get("rawPath", "")
    params = event.get("queryStringParameters") or {}
    try:
        if path.endswith("/history"):
            return response(200, get_history(params))
        return response(200, get_status())
    except ValueError as e:
        return response(400, {"message": str(e)})


def response(status, body):
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
        "body": json.dumps(body, ensure_ascii=False),
    }


def properties_of(asset_id):
    """アセットのプロパティ名 → プロパティ ID の対応表を作る（DescribeAsset）。"""
    if asset_id not in property_ids:
        asset = sitewise.describe_asset(assetId=asset_id)
        property_ids[asset_id] = {p["name"]: p["id"] for p in asset["assetProperties"]}
    return property_ids[asset_id]


def variant_value(variant):
    for key in ("doubleValue", "integerValue", "stringValue", "booleanValue"):
        if key in variant:
            return variant[key]
    return None


def get_latest(requests):
    """BatchGetAssetPropertyValue で最新値をまとめて取る。requests = [(キー, アセット ID, プロパティ名)]"""
    entries, keys = [], {}
    for i, (key, asset_id, name) in enumerate(requests):
        entry_id = f"e{i}"
        entries.append({"entryId": entry_id, "assetId": asset_id, "propertyId": properties_of(asset_id)[name]})
        keys[entry_id] = key
    values = {}
    for i in range(0, len(entries), 128):  # 1 回の呼び出しは 128 件まで
        result = sitewise.batch_get_asset_property_value(entries=entries[i : i + 128])
        for item in result.get("successEntries", []):
            apv = item.get("assetPropertyValue")
            if apv:
                values[keys[item["entryId"]]] = {
                    "value": variant_value(apv["value"]),
                    "ts": apv["timestamp"]["timeInSeconds"],
                }
        for item in result.get("errorEntries", []):
            print(f"! 取得に失敗しました: {keys[item['entryId']]} {item.get('errorMessage')}")
    return values


def get_status():
    requests = [(("line", name), LINE_ASSET_ID, name) for name in LINE_FIELDS]
    for eq_id, asset_id in EQUIPMENT_ASSETS.items():
        requests += [((eq_id, name), asset_id, name) for name in EQUIPMENT_FIELDS]
    values = get_latest(requests)

    def pick(owner, names):
        return {name: values.get((owner, name), {}).get("value") for name in names}

    equipment = []
    for eq in FACTORY["equipment"]:
        item = {"id": eq["id"], "name": eq["name"], "type": eq["type"], "position": eq["position"]}
        item.update(pick(eq["id"], EQUIPMENT_FIELDS))
        item["updatedAt"] = values.get((eq["id"], "temperature"), {}).get("ts")
        equipment.append(item)
    return {
        "factoryName": FACTORY["factoryName"],
        "lineName": FACTORY["lineName"],
        "threshold": ANOMALY_THRESHOLD,
        "line": pick("line", LINE_FIELDS),
        "equipment": equipment,
        "now": int(time.time()),
    }


def get_history(params):
    eq_id = params.get("equipment", "")
    if eq_id not in EQUIPMENT_ASSETS:
        raise ValueError(f"equipment には {', '.join(EQUIPMENT_ASSETS)} のどれかを指定してください")
    minutes = min(max(int(params.get("minutes", "30")), 1), 180)
    asset_id = EQUIPMENT_ASSETS[eq_id]
    end = int(time.time())
    series = {}
    for name in HISTORY_FIELDS:
        points, token = [], None
        while True:
            kwargs = {
                "assetId": asset_id,
                "propertyId": properties_of(asset_id)[name],
                "startDate": end - minutes * 60,
                "endDate": end,
                "timeOrdering": "ASCENDING",
                "maxResults": 250,
            }
            if token:
                kwargs["nextToken"] = token
            result = sitewise.get_asset_property_value_history(**kwargs)
            points += [
                [p["timestamp"]["timeInSeconds"], variant_value(p["value"])]
                for p in result.get("assetPropertyValueHistory", [])
            ]
            token = result.get("nextToken")
            if not token or len(points) >= 2000:
                break
        series[name] = points
    return {"equipment": eq_id, "minutes": minutes, "threshold": ANOMALY_THRESHOLD, "series": series}
