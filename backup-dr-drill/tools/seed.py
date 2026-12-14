"""ミナモ予約の架空のデータを入れ、「正しい状態」の記録（ベースライン）を取る。

    python seed.py                 # 予約 200 件 + サイトのファイルを入れ、ベースラインを記録
    python seed.py --count 500     # 件数を変える
    python seed.py --no-site       # サイトのファイルは入れない

データはすべて架空です。同じ件数で何度実行しても、同じ中身になります（乱数の種を固定）。
ベースラインは tools/.drill/baseline.json に保存し、verify.py が比べるときに使います。
"""
import argparse
import random
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import boto3

from common import (PRIMARY_REGION, assert_drill_bucket, assert_drill_table, bucket_fingerprint,
                    out, save_record, table_fingerprint)

SHOPS = ["ミナモ整体 港町店", "ミナモ整体 駅前店", "ミナモヘアサロン 本町店", "ミナモ料理教室 北口店"]
FAMILY = ["青海", "川瀬", "波多野", "汐見", "湊", "浜辺", "岬", "渚", "潮田", "磯村"]
GIVEN = ["そら", "みお", "かい", "なぎ", "うみ", "しお", "ほたる", "りく", "あおい", "ちひろ"]
TIMES = ["10:00", "11:00", "13:00", "14:00", "15:00", "16:00", "17:00", "18:00"]

SITE_DIR = Path(__file__).resolve().parent.parent / "site"
NOTICES = {
    "notices/2026-12-01-holiday.txt": "年末年始の営業について：12/30〜1/3 はお休みです。（架空のお知らせ）\n",
    "notices/2026-12-05-new-shop.txt": "北口店で料理教室を始めました。（架空のお知らせ）\n",
    "notices/2026-12-10-maintenance.txt": "予約システムの点検：毎月第 2 火曜 2:00〜3:00。（架空のお知らせ）\n",
    "menus/seitai.txt": "整体 60 分 / 90 分（架空のメニュー）\n",
    "menus/hair.txt": "カット / カラー / ヘッドスパ（架空のメニュー）\n",
    "menus/cooking.txt": "季節の和食 / パン作り / 親子クラス（架空のメニュー）\n",
}


def make_items(count: int) -> list:
    rnd = random.Random(20261214)
    base_day = date(2026, 12, 15)
    created = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)
    items = []
    for i in range(1, count + 1):
        stamp = (created + timedelta(minutes=17 * i)).isoformat(timespec="seconds")
        items.append({
            "id": f"R-{i:05d}",
            "shop": rnd.choice(SHOPS),
            "date": (base_day + timedelta(days=rnd.randint(0, 30))).isoformat(),
            "time": rnd.choice(TIMES),
            "guestName": f"{rnd.choice(FAMILY)} {rnd.choice(GIVEN)}",
            "people": rnd.randint(1, 4),
            "status": rnd.choice(["CONFIRMED"] * 9 + ["CANCELLED"]),
            "createdAt": stamp,
            "updatedAt": stamp,
            "createdIn": PRIMARY_REGION,
        })
    return items


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--count", type=int, default=200)
    ap.add_argument("--no-site", action="store_true")
    args = ap.parse_args()

    table_name = out("primary", "TableName")
    assert_drill_table(table_name, PRIMARY_REGION)
    table = boto3.resource("dynamodb", region_name=PRIMARY_REGION).Table(table_name)

    items = make_items(args.count)
    with table.batch_writer(overwrite_by_pkeys=["id"]) as bw:
        for it in items:
            bw.put_item(Item=it)
    print(f"予約を {len(items)} 件書き込みました（{table_name}）")

    bucket = out("primary", "SiteBucketName")
    if not args.no_site:
        region = assert_drill_bucket(bucket)
        s3 = boto3.client("s3", region_name=region)
        index = SITE_DIR / "index.html"
        s3.put_object(Bucket=bucket, Key="index.html", Body=index.read_bytes(),
                      ContentType="text/html; charset=utf-8")
        for key, text in NOTICES.items():
            s3.put_object(Bucket=bucket, Key=key, Body=text.encode("utf-8"),
                          ContentType="text/plain; charset=utf-8")
        print(f"サイトのファイルを {1 + len(NOTICES)} 個アップロードしました（{bucket}）")

    print("ベースライン（正しい状態の記録）を取っています…")
    baseline = {
        "table": table_fingerprint(table_name, PRIMARY_REGION),
        "bucket": bucket_fingerprint(bucket, PRIMARY_REGION),
    }
    path = save_record("baseline", baseline)
    print(f"  テーブル: {baseline['table']['count']} 件  チェックサム {baseline['table']['checksum']}")
    print(f"  バケット: {baseline['bucket']['count']} 個  チェックサム {baseline['bucket']['checksum']}")
    print(f"  保存先: {path}")


if __name__ == "__main__":
    main()
