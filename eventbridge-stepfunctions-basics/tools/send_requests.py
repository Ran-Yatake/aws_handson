"""こもれび清掃サービスの「受付」の代わり：架空の作業依頼を、イベントバスに発行する。

使い方（例）:
  python send_requests.py --count 3                    # ふつうの依頼（3 万円未満）を 3 件
  python send_requests.py --count 1 --large            # 高額の依頼（3 万円以上・承認が必要）
  python send_requests.py --count 1 --simulate busy    # 予定表システムが混雑（05 章の実験）
  python send_requests.py --count 1 --large --approval-timeout 60   # 承認の期限を 60 秒にする
  python send_requests.py --id KR-9001                 # 依頼番号を決めて送る（2 回送って、二重処理を試す）
  python send_requests.py --count 1 --dry-run          # 送らずに、中身だけ見る

★ PutEvents は「受け付けた」だけで成功を返します。ルールに合わなければ、イベントは静かに捨てられます。
"""
import argparse
import json
import random
import sys
from datetime import datetime, timedelta, timezone

import boto3

JST = timezone(timedelta(hours=9))

# 架空のお客さん・部屋・金額
CUSTOMERS = ["みなも書店（架空）", "あさぎり会館（架空）", "つむぎ歯科（架空）", "ほたる保育園（架空）"]
ROOMS = [("玄関ホール", 40), ("事務室", 30), ("会議室", 45), ("階段", 25), ("給湯室", 20)]


def make_requests(args) -> list[dict]:
    now = datetime.now(JST)
    out = []
    for i in range(args.count):
        rooms = random.sample(ROOMS, random.choice([2, 3]))
        amount = random.choice([36000, 48000, 60000]) if args.large else random.choice([8000, 12000, 18000])
        req = {
            "request_id": args.id or f"KR-{now:%m%d%H%M%S}-{i + 1:02d}",
            "customer": random.choice(CUSTOMERS),
            "area": args.area or random.choice(["north", "south"]),
            "service": args.service or ("window" if args.large else "daily"),
            "visit_date": f"{now + timedelta(days=random.randint(3, 14)):%Y-%m-%d}",
            "amount": amount,
            "rooms": [{"name": n, "minutes": m} for n, m in rooms],
        }
        if args.simulate != "none":
            req["simulate"] = args.simulate
        if args.approval_timeout:
            req["approval_timeout_seconds"] = args.approval_timeout
        out.append(req)
    return out


def main() -> None:
    p = argparse.ArgumentParser(description="架空の作業依頼を EventBridge のイベントバスに発行する")
    p.add_argument("--bus", default="komorebi-bus", help="イベントバスの名前（既定 komorebi-bus）")
    p.add_argument("--count", type=int, default=1, help="依頼の数（1〜50）")
    p.add_argument("--large", action="store_true", help="高額（3 万円以上）の依頼にする")
    p.add_argument("--service", choices=["daily", "window"], help="daily=日常清掃、window=窓清掃")
    p.add_argument("--area", choices=["north", "south", "island"], help="island には行ける班がない")
    p.add_argument("--simulate", choices=["none", "busy", "down"], default="none", help="わざと失敗させる")
    p.add_argument("--approval-timeout", type=int, default=0, help="承認の期限（秒）。省略すると 3600 秒")
    p.add_argument("--id", help="依頼番号を指定する（--count 1 のときだけ）")
    p.add_argument("--source", default="komorebi.reception", help="イベントの source（変えるとルールに合わなくなる）")
    p.add_argument("--dry-run", action="store_true", help="送らずに中身を表示する")
    p.add_argument("--region", default="ap-northeast-1")
    args = p.parse_args()
    if not 1 <= args.count <= 50:
        sys.exit("--count は 1〜50 にしてください")
    if args.id and args.count != 1:
        sys.exit("--id を使うときは --count 1 にしてください")

    reqs = make_requests(args)
    entries = [{"EventBusName": args.bus, "Source": args.source, "DetailType": "WorkRequested",
                "Detail": json.dumps(r, ensure_ascii=False)} for r in reqs]
    for r in reqs:
        print(f"  {r['request_id']}  {r['customer']}  {r['area']}  {r['service']}  {r['amount']:>6,} 円  "
              f"部屋 {len(r['rooms'])}")
    if args.dry_run:
        print(json.dumps(entries, ensure_ascii=False, indent=2))
        return

    client = boto3.client("events", region_name=args.region)
    # 存在しないバスに送っても PutEvents はエラーにならないので、先に確かめる
    try:
        client.describe_event_bus(Name=args.bus)
    except client.exceptions.ResourceNotFoundException:
        sys.exit(f"イベントバス {args.bus} が見つかりません（名前とリージョンを確認してください）")
    failed = 0
    for i in range(0, len(entries), 10):  # PutEvents は 1 回に 10 件まで
        res = client.put_events(Entries=entries[i:i + 10])
        failed += res["FailedEntryCount"]
        for e in res["Entries"]:
            if "ErrorCode" in e:
                print(f"  ! 失敗: {e['ErrorCode']} {e.get('ErrorMessage')}")
    print(f"\nイベントバス {args.bus} に {len(entries) - failed} 件を発行しました（失敗 {failed} 件）。")


if __name__ == "__main__":
    main()
