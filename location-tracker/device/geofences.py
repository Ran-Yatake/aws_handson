"""ジオフェンス（地図上の仮想の柵）を登録・一覧表示・削除する。

使い方:
    python geofences.py put     # geofences.json の内容を登録（同じ ID は上書き）
    python geofences.py list    # 登録済みのジオフェンスを表示
    python geofences.py delete  # geofences.json に書かれたジオフェンスを削除

ジオフェンスの定義は geofences.json を編集して変更できる。
座標は Amazon Location に合わせて [経度, 緯度] の順で書くこと（逆にすると海の上になる！）。
"""

import argparse
import json
import pathlib

import boto3

BASE_DIR = pathlib.Path(__file__).resolve().parent
COLLECTION_NAME = "DeliveryGeofences"


def load_definitions():
    return json.loads((BASE_DIR / "geofences.json").read_text(encoding="utf-8"))


def put(geo):
    entries = []
    for g in load_definitions():
        entries.append(
            {
                "GeofenceId": g["id"],
                # 円形のジオフェンス: 中心 [経度, 緯度] と半径（メートル）
                "Geometry": {"Circle": {"Center": g["center"], "Radius": g["radiusMeters"]}},
                # 任意のプロパティ（最大 3 つ）。イベントにも含まれて届く
                "GeofenceProperties": {"name": g["name"]},
            }
        )
    result = geo.batch_put_geofence(CollectionName=COLLECTION_NAME, Entries=entries)
    for ok in result["Successes"]:
        print(f"登録しました: {ok['GeofenceId']}")
    for err in result["Errors"]:
        print(f"! 登録に失敗: {err['GeofenceId']} - {err['Error']['Message']}")


def list_geofences(geo):
    count = 0
    for page in geo.get_paginator("list_geofences").paginate(CollectionName=COLLECTION_NAME):
        for e in page["Entries"]:
            count += 1
            name = (e.get("GeofenceProperties") or {}).get("name", "")
            circle = e["Geometry"].get("Circle")
            shape = f"円 中心={circle['Center']} 半径={circle['Radius']}m" if circle else "多角形"
            print(f"- {e['GeofenceId']:<12} {name:<16} {shape} ({e['Status']})")
    print(f"合計 {count} 件")


def delete(geo):
    ids = [g["id"] for g in load_definitions()]
    result = geo.batch_delete_geofence(CollectionName=COLLECTION_NAME, GeofenceIds=ids)
    for err in result["Errors"]:
        print(f"! 削除に失敗: {err['GeofenceId']} - {err['Error']['Message']}")
    print(f"{len(ids) - len(result['Errors'])} 件を削除しました")


def main():
    parser = argparse.ArgumentParser(description="ジオフェンスを管理します")
    parser.add_argument("command", choices=["put", "list", "delete"])
    parser.add_argument("--region", default=None, help="リージョン（省略時は AWS CLI の設定を使う）")
    args = parser.parse_args()

    geo = boto3.client("location", region_name=args.region)
    {"put": put, "list": list_geofences, "delete": delete}[args.command](geo)


if __name__ == "__main__":
    main()
