"""訓練用に「事故」を起こす（教材のテーブル・バケットだけ）。

    python break.py delete-items --count 30          # 誤削除：予約をランダムに 30 件消す
    python break.py corrupt-items --count 20         # データ破損：予約 20 件の中身を書き換える
    python break.py delete-objects --prefix notices/ # S3 の誤削除：お知らせのファイルを消す
    python break.py overwrite-object --key index.html  # S3 の上書き：トップページを壊れた中身にする

すべて、--yes を付けないと「予定」を表示するだけで何もしません。

安全装置:
  - 対象は、スタックの出力にある **教材のテーブル・バケットだけ**（名前の決まり + Project タグを確認）
  - 東京（プライマリ）の教材のリソースにしか触れない
  - 起こした時刻を tools/.drill/break-log.json に記録する（PITR で「事故の直前」に戻すため）
"""
import argparse
import random
import sys

import boto3

from common import (PRIMARY_REGION, append_log, assert_drill_bucket, assert_drill_table, confirm,
                    iso, jst, now_utc, out, scan_all)


def _table():
    name = out("primary", "TableName")
    assert_drill_table(name, PRIMARY_REGION)
    return name, boto3.resource("dynamodb", region_name=PRIMARY_REGION).Table(name)


def _pick(items: list, count: int) -> list:
    if not items:
        sys.exit("テーブルが空です。先に seed.py を実行してください。")
    return random.sample(items, min(count, len(items)))


def delete_items(args) -> None:
    name, table = _table()
    targets = _pick(scan_all(name, PRIMARY_REGION), args.count)
    print(f"予定: {name} から予約を {len(targets)} 件削除（例: {', '.join(t['id'] for t in targets[:5])} …）")
    if not confirm(args.yes, "削除する"):
        return
    before = now_utc()
    with table.batch_writer() as bw:
        for t in targets:
            bw.delete_item(Key={"id": t["id"]})
    append_log("break-log", {"kind": "delete-items", "target": name, "count": len(targets),
                             "before": iso(before), "ids": [t["id"] for t in targets]})
    print(f"削除しました（{jst(before)} の直前の状態に戻せば元どおりです）")


def corrupt_items(args) -> None:
    name, table = _table()
    targets = _pick(scan_all(name, PRIMARY_REGION), args.count)
    print(f"予定: {name} の予約 {len(targets)} 件を、壊れた中身に書き換え（人数 0・名前「???」・状態 BROKEN）")
    if not confirm(args.yes, "書き換える"):
        return
    before = now_utc()
    for t in targets:
        table.update_item(
            Key={"id": t["id"]},
            UpdateExpression="SET guestName = :g, people = :p, #s = :s, updatedAt = :u",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={":g": "???", ":p": 0, ":s": "BROKEN", ":u": iso(now_utc())},
        )
    append_log("break-log", {"kind": "corrupt-items", "target": name, "count": len(targets),
                             "before": iso(before), "ids": [t["id"] for t in targets]})
    print(f"書き換えました（{jst(before)} の直前の状態に戻せば元どおりです）")


def _bucket():
    name = out("primary", "SiteBucketName")
    region = assert_drill_bucket(name)
    return name, boto3.client("s3", region_name=region)


def delete_objects(args) -> None:
    bucket, s3 = _bucket()
    keys = [o["Key"] for p in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=args.prefix)
            for o in p.get("Contents", [])]
    if not keys:
        sys.exit(f"{bucket} に {args.prefix} で始まるファイルがありません。")
    print(f"予定: {bucket} から {len(keys)} 個のファイルを削除（{', '.join(keys[:4])} …）")
    print("      バージョニングが有効なので、実際には「削除マーカー」が付くだけです")
    if not confirm(args.yes, "削除する"):
        return
    before = now_utc()
    s3.delete_objects(Bucket=bucket, Delete={"Objects": [{"Key": k} for k in keys], "Quiet": True})
    append_log("break-log", {"kind": "delete-objects", "target": bucket, "count": len(keys),
                             "before": iso(before), "keys": keys})
    print("削除しました（restore.py s3-undelete で戻せます）")


def overwrite_object(args) -> None:
    bucket, s3 = _bucket()
    print(f"予定: {bucket} の {args.key} を、壊れた中身で上書き")
    if not confirm(args.yes, "上書きする"):
        return
    before = now_utc()
    body = "<!doctype html><meta charset='utf-8'><h1>（訓練）ページが壊れました</h1>\n"
    s3.put_object(Bucket=bucket, Key=args.key, Body=body.encode("utf-8"),
                  ContentType="text/html; charset=utf-8")
    append_log("break-log", {"kind": "overwrite-object", "target": bucket, "count": 1,
                             "before": iso(before), "keys": [args.key]})
    print("上書きしました（restore.py s3-rollback で戻せます）")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("delete-items"); p.add_argument("--count", type=int, default=30)
    p = sub.add_parser("corrupt-items"); p.add_argument("--count", type=int, default=20)
    p = sub.add_parser("delete-objects"); p.add_argument("--prefix", default="notices/")
    p = sub.add_parser("overwrite-object"); p.add_argument("--key", default="index.html")
    for sp in sub.choices.values():
        sp.add_argument("--yes", action="store_true", help="本当に実行する")
    args = ap.parse_args()
    {"delete-items": delete_items, "corrupt-items": corrupt_items,
     "delete-objects": delete_objects, "overwrite-object": overwrite_object}[args.cmd](args)


if __name__ == "__main__":
    main()
