"""SiteWise の設備アセットの属性 anomaly_threshold（しきい値）を、cdk.json の値にそろえる。

使い方:
    python set_threshold.py          # infra/cdk.json の anomalyThreshold を 3 台すべてに書き込む
    python set_threshold.py 2.2      # 値を直接指定する

なぜ必要？
  アセットモデルの「既定値 (defaultValue)」は、アセットを作ったときにだけ使われる。
  あとから cdk.json を変えて cdk deploy しても、作成済みのアセットの属性は変わらない。
  そこで、アセットごとの属性値をこのスクリプトで書き換える（変換 anomaly_flag がこの値を使う）。
"""

import argparse
import json
import time

from common import TOOLS_DIR, session, stack_outputs

CDK_JSON = TOOLS_DIR.parent / "infra" / "cdk.json"


def main():
    parser = argparse.ArgumentParser(description="設備アセットのしきい値（属性）を書き換えます")
    parser.add_argument("threshold", nargs="?", type=float, default=None, help="しきい値（省略時は cdk.json の値）")
    args = parser.parse_args()

    threshold = args.threshold
    if threshold is None:
        threshold = float(json.loads(CDK_JSON.read_text(encoding="utf-8"))["context"]["anomalyThreshold"])

    s = session()
    sitewise = s.client("iotsitewise")
    line_id = stack_outputs(s)["LineAssetId"]

    # ライン → 階層 equipment → 子アセット（設備）をたどる
    line = sitewise.describe_asset(assetId=line_id)
    hierarchy_id = line["assetHierarchies"][0]["id"]
    children = sitewise.list_associated_assets(assetId=line_id, hierarchyId=hierarchy_id)["assetSummaries"]

    entries = []
    for child in children:
        asset = sitewise.describe_asset(assetId=child["id"])
        prop_id = next(p["id"] for p in asset["assetProperties"] if p["name"] == "anomaly_threshold")
        entries.append(
            {
                "entryId": child["name"].replace("-", ""),
                "assetId": child["id"],
                "propertyId": prop_id,
                "propertyValues": [
                    {"value": {"doubleValue": threshold}, "timestamp": {"timeInSeconds": int(time.time())}}
                ],
            }
        )
        print(f"  {child['name']}: anomaly_threshold = {threshold}")

    result = sitewise.batch_put_asset_property_value(entries=entries)
    if result.get("errorEntries"):
        print(f"! 書き込みに失敗したものがあります: {result['errorEntries']}")
    else:
        print("SiteWise の属性を書き換えました。変換 anomaly_flag は、これ以降のデータからこの値で計算されます。")


if __name__ == "__main__":
    main()
