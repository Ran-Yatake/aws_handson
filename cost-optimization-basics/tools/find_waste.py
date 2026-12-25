"""無駄になっていそうなリソースを探して、一覧にする。

★ 読むだけです。何も削除・変更しません。消すかどうかは人が確かめて決めます。
  呼ぶのは EC2 と CloudWatch Logs の Describe 系の API だけ（料金はかからない）。
  1 リクエストごとに課金される Cost Explorer の API は使いません。

使い方:
  python find_waste.py --sample            # 架空の「はやぶさ運送」の台帳（CSV）で練習。AWS に接続しない
  python find_waste.py                     # 自分のアカウントを調べる（東京リージョン）
  python find_waste.py --snapshot-days 0   # 作ったばかりのスナップショットも「古い」とみなす（実習用）
"""
import argparse
from datetime import date, datetime, timezone

from common import HOURS_PER_MONTH, prices, read_csv

SAMPLE_TODAY = date(2026, 11, 30)  # サンプルの台帳を作った日


def from_sample() -> list[dict]:
    items = []
    for r in read_csv("hayabusa_resources.csv"):
        items.append({
            "type": r["type"], "id": r["id"], "name": r["name"], "state": r["state"],
            "gb": float(r["size_gb"] or 0), "kind": r["volume_type"],
            "created": date.fromisoformat(r["created"]) if r["created"] else None,
            "env": r["environment"], "auto_stop": r["auto_stop"], "retention": r["retention_days"],
        })
    return items


def from_aws(region: str) -> list[dict]:
    import boto3  # サンプルだけ使う人は boto3 がなくても動く

    ec2 = boto3.client("ec2", region_name=region)
    logs = boto3.client("logs", region_name=region)

    def item(type_, id_, tags=(), **kw):
        t = {x["Key"]: x["Value"] for x in tags or ()}
        return {"type": type_, "id": id_, "name": t.get("Name", "(名前なし)"), "env": t.get("Environment", ""),
                "auto_stop": t.get("AutoStop", ""), "state": "", "gb": 0.0, "kind": "", "created": None,
                "retention": "", **kw}

    items = []
    for page in ec2.get_paginator("describe_volumes").paginate():
        for v in page["Volumes"]:
            items.append(item("volume", v["VolumeId"], v.get("Tags"), state=v["State"], gb=float(v["Size"]),
                              kind=v["VolumeType"], created=v["CreateTime"].date()))
    for a in ec2.describe_addresses()["Addresses"]:
        state = "associated" if a.get("AssociationId") else "unassociated"
        items.append(item("address", a.get("AllocationId", a["PublicIp"]), a.get("Tags"), state=state))
    for page in ec2.get_paginator("describe_snapshots").paginate(OwnerIds=["self"]):
        for s in page["Snapshots"]:
            items.append(item("snapshot", s["SnapshotId"], s.get("Tags"), state=s["State"],
                              gb=float(s["VolumeSize"]), created=s["StartTime"].date()))
    for page in ec2.get_paginator("describe_instances").paginate():
        for res in page["Reservations"]:
            for i in res["Instances"]:
                items.append(item("instance", i["InstanceId"], i.get("Tags"), state=i["State"]["Name"],
                                  kind=i["InstanceType"]))
    for page in logs.get_paginator("describe_log_groups").paginate():
        for g in page["logGroups"]:
            items.append(item("log_group", g["logGroupName"], name=g["logGroupName"],
                              gb=g.get("storedBytes", 0) / 1024 ** 3, retention=str(g.get("retentionInDays", ""))))
    return items


def check(items: list[dict], today: date, snapshot_days: int) -> list[tuple[str, list[tuple[str, float | None]]]]:
    """無駄の種類ごとに (説明, 1 か月の目安 USD) を集める。金額が出せないものは None"""
    p = prices()
    groups = {k: [] for k in ("volume", "address", "snapshot", "log", "gp2", "instance", "stopped")}
    for x in items:
        label = f"{x['id']}  {x['name']}" if x["id"] != x["name"] else x["id"]
        if x["type"] == "volume" and x["state"] == "available":
            price = p.get(f"ebs.{x['kind']}")
            groups["volume"].append((f"{label}  {x['gb']:.0f} GB {x['kind']}", price and x["gb"] * price))
        elif x["type"] == "volume" and x["kind"] == "gp2":
            groups["gp2"].append((f"{label}  {x['gb']:.0f} GB", x["gb"] * (p["ebs.gp2"] - p["ebs.gp3"])))
        elif x["type"] == "address" and x["state"] == "unassociated":
            groups["address"].append((label, HOURS_PER_MONTH * p["ipv4"]))
        elif x["type"] == "snapshot" and x["created"] and (today - x["created"]).days >= snapshot_days:
            age = (today - x["created"]).days
            groups["snapshot"].append((f"{label}  {x['gb']:.0f} GB  {age} 日前", x["gb"] * p["ebs.snapshot"]))
        elif x["type"] == "log_group" and not x["retention"]:
            groups["log"].append((f"{label}  {x['gb']:.2f} GB", x["gb"] * p["logs.store"]))
        elif x["type"] == "instance" and x["state"] == "running" and x["env"] == "dev" and not x["auto_stop"]:
            groups["instance"].append((f"{label}  {x['kind']}", None))
        elif x["type"] == "instance" and x["state"] == "stopped":
            groups["stopped"].append((f"{label}  {x['kind']}", None))
    titles = {
        "volume": "どこにも付いていない EBS ボリューム",
        "address": "使われていない Elastic IP",
        "snapshot": f"{snapshot_days} 日以上前のスナップショット（金額は上限の目安。実際は変更のあった分だけ）",
        "log": "保持期間のないロググループ（ずっとたまり続ける）",
        "gp2": "gp2 のボリューム（金額は gp3 に変えたときの差）",
        "instance": "停止スケジュールのない開発用インスタンス（Environment=dev で AutoStop タグなし）",
        "stopped": "停止中のインスタンス（EBS の料金は続く）",
    }
    return [(titles[k], v) for k, v in groups.items()]


def main() -> None:
    ap = argparse.ArgumentParser(description="無駄になっていそうなリソースを探す（読むだけ・削除しない）")
    ap.add_argument("--sample", action="store_true", help="架空の台帳（CSV）を使う。AWS に接続しない")
    ap.add_argument("--region", default="ap-northeast-1")
    ap.add_argument("--snapshot-days", type=int, default=90, help="何日前より古いスナップショットを出すか")
    args = ap.parse_args()
    if args.sample:
        print("■ 架空の「はやぶさ運送」の台帳（2026-11-30 時点）\n")
        items, today = from_sample(), SAMPLE_TODAY
    else:
        print(f"■ リージョン: {args.region}\n")
        items, today = from_aws(args.region), datetime.now(timezone.utc).date()

    total, count = 0.0, 0
    for title, found in check(items, today, args.snapshot_days):
        print(f"■ {title}: {len(found)} 件")
        for text, usd in found:
            count += 1
            total += usd or 0
            print(f"  ★ {text}" + (f"  約 {usd:,.2f} USD/月" if usd is not None else ""))
        print()
    print(f"見直しの候補: {count} 件、金額の目安 {total:,.2f} USD/月（練習用の単価で計算）")
    print("このツールは何も削除しません。使っている人がいないかを確かめてから、コンソールで対処してください。")


if __name__ == "__main__":
    main()
