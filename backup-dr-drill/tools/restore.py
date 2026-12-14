"""バックアップから戻す（リストア）。DynamoDB は必ず「別の名前のテーブル」に戻します。

DynamoDB:
    python restore.py pitr --before-break          # PITR：break.py の事故の直前の状態を、別名のテーブルに戻す
    python restore.py pitr --minutes-ago 10        # PITR：10 分前の状態を戻す
    python restore.py backup                       # AWS Backup：東京のいちばん新しいリカバリーポイントから戻す
    python restore.py to-osaka                     # AWS Backup：大阪にコピーしたリカバリーポイントから、大阪にテーブルを作る
    python restore.py copy-back --from <テーブル名>  # 戻したテーブルから、本番のテーブルへ「足りない・違う」予約を書き戻す
    python restore.py copy-back --from backup-dr-drill-reservations-dr --from-region osaka   # フェイルバック
    python restore.py drop --name <テーブル名> [--region osaka] --yes   # 戻したテーブル・大阪のテーブルを消す

S3:
    python restore.py s3-undelete --prefix notices/   # 削除マーカーを消して、消したファイルを元に戻す
    python restore.py s3-rollback --key index.html    # 1 つ前のバージョンを、いまのバージョンとして戻す

記録は tools/.drill/restore-log.json に残ります（rto_timer.py が RPO の計算に使います）。
"""
import argparse
import sys
import time
from datetime import datetime, timedelta, timezone

import boto3
from botocore.exceptions import ClientError

from common import (DR_REGION, DR_TABLE, MAIN_TABLE, PRIMARY_REGION, RESTORED_PREFIX, VAULTS,
                    append_log, assert_drill_bucket, assert_drill_table, confirm, iso, jst,
                    load_record, now_utc, out, region_of, scan_all, item_hash)

POLL = 15


def _restored_name() -> str:
    return RESTORED_PREFIX + datetime.now().strftime("%m%d-%H%M%S")


def _wait_table(name: str, region: str) -> None:
    ddb = boto3.client("dynamodb", region_name=region)
    started, last = time.time(), None
    while True:
        try:
            status = ddb.describe_table(TableName=name)["Table"]["TableStatus"]
        except ClientError:
            status = "(まだ見えない)"
        if status != last:
            print(f"  {time.strftime('%H:%M:%S')}  テーブル {name}: {status}")
            last = status
        if status == "ACTIVE":
            print(f"  かかった時間: {int(time.time() - started)} 秒")
            return
        time.sleep(POLL)


# ---------- PITR ----------

def pitr(args) -> None:
    ddb = boto3.client("dynamodb", region_name=PRIMARY_REGION)
    source = out("primary", "TableName")
    assert_drill_table(source, PRIMARY_REGION)
    desc = ddb.describe_continuous_backups(TableName=source)["ContinuousBackupsDescription"]
    pitr_desc = desc.get("PointInTimeRecoveryDescription", {})
    if pitr_desc.get("PointInTimeRecoveryStatus") != "ENABLED":
        sys.exit("PITR が有効ではありません（03 章のデプロイを確認してください）。")
    earliest = pitr_desc["EarliestRestorableDateTime"]
    latest = pitr_desc["LatestRestorableDateTime"]

    if args.before_break:
        log = load_record("break-log", default=[])
        table_breaks = [e for e in log if e["kind"] in ("delete-items", "corrupt-items")]
        if not table_breaks:
            sys.exit("break-log に、テーブルの事故の記録がありません。--minutes-ago か --time を使ってください。")
        when = datetime.fromisoformat(table_breaks[-1]["before"]) - timedelta(seconds=30)
    elif args.time:
        when = datetime.fromisoformat(args.time)
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone(timedelta(hours=9)))  # 時差がなければ日本時間とみなす
    else:
        when = now_utc() - timedelta(minutes=args.minutes_ago)

    print(f"戻したい時刻      : {jst(when)}")
    print(f"戻せるいちばん古い: {jst(earliest)}")
    print(f"戻せるいちばん新しい: {jst(latest)}（ふつう、いまの約 5 分前）")
    if when < earliest:
        sys.exit("戻したい時刻が、PITR で戻せる範囲より古いです。")
    if when > latest:
        wait = int((when - latest).total_seconds()) + 30
        sys.exit(f"戻したい時刻が、まだ戻せる範囲に入っていません。あと {wait} 秒ほど待ってから、もう一度実行してください。")

    target = _restored_name()
    print(f"\n{source} の {jst(when)} の状態を、新しいテーブル {target} に戻します")
    t0 = now_utc()
    ddb.restore_table_to_point_in_time(
        SourceTableName=source, TargetTableName=target, RestoreDateTime=when,
        BillingModeOverride="PAY_PER_REQUEST",
    )
    _wait_table(target, PRIMARY_REGION)
    append_log("restore-log", {"kind": "pitr", "target": target, "region": PRIMARY_REGION,
                               "pointInTime": iso(when), "startedAt": iso(t0), "finishedAt": iso(now_utc())})
    print(f"\n次は: python verify.py table --name {target}")


# ---------- AWS Backup ----------

def _latest_point(region: str, vault: str) -> dict:
    backup = boto3.client("backup", region_name=region)
    points = []
    for page in backup.get_paginator("list_recovery_points_by_backup_vault").paginate(BackupVaultName=vault):
        points += [p for p in page.get("RecoveryPoints", [])
                   if p.get("Status") == "COMPLETED" and p.get("ResourceType") == "DynamoDB"]
    if not points:
        sys.exit(f"{vault}（{region}）に、使えるリカバリーポイントがありません。04 章の backup_now.py を先に実行してください。")
    return max(points, key=lambda p: p["CreationDate"])


def restore_from_backup(region_key: str, recovery_point: str, target: str) -> None:
    region = region_of(region_key)
    vault = VAULTS[region_key]
    backup = boto3.client("backup", region_name=region)
    if recovery_point == "latest":
        rp = _latest_point(region, vault)
    else:
        rp = backup.describe_recovery_point(BackupVaultName=vault, RecoveryPointArn=recovery_point)
    rp_arn, created = rp["RecoveryPointArn"], rp["CreationDate"]
    role_arn = out("primary" if region == PRIMARY_REGION else "dr", "BackupRoleArn")

    if not (target.startswith(RESTORED_PREFIX) or (target == DR_TABLE and region == DR_REGION)):
        sys.exit(f"安全装置：リストア先 {target} は、教材の決まった名前ではありません。")
    try:
        boto3.client("dynamodb", region_name=region).describe_table(TableName=target)
        sys.exit(f"テーブル {target}（{region}）はすでにあります。先に restore.py drop で消してください。")
    except ClientError:
        pass

    meta = backup.get_recovery_point_restore_metadata(
        BackupVaultName=vault, RecoveryPointArn=rp_arn)["RestoreMetadata"]
    meta["targetTableName"] = target
    print(f"リカバリーポイント: {jst(created)} 作成（…{rp_arn[-24:]}）")
    print(f"リストア先        : {target}（{region}）")
    t0 = now_utc()
    job_id = backup.start_restore_job(RecoveryPointArn=rp_arn, Metadata=meta, IamRoleArn=role_arn,
                                      ResourceType="DynamoDB")["RestoreJobId"]
    print(f"リストアのジョブを始めました: {job_id}")
    last = None
    while True:
        job = backup.describe_restore_job(RestoreJobId=job_id)
        status = job["Status"]
        if status != last:
            print(f"  {time.strftime('%H:%M:%S')}  リストア: {status}")
            last = status
        if status in ("COMPLETED", "ABORTED", "FAILED"):
            break
        time.sleep(POLL)
    if status != "COMPLETED":
        sys.exit(f"リストアに失敗しました: {job.get('StatusMessage', '')}")
    _wait_table(target, region)
    append_log("restore-log", {"kind": "backup", "target": target, "region": region,
                               "recoveryPointArn": rp_arn, "pointInTime": iso(created),
                               "startedAt": iso(t0), "finishedAt": iso(now_utc())})
    print(f"\n次は: python verify.py table --name {target}" + (" --region osaka" if region == DR_REGION else ""))


def backup_cmd(args) -> None:
    restore_from_backup(args.region, args.recovery_point, args.target or _restored_name())


def to_osaka(args) -> None:
    restore_from_backup("osaka", args.recovery_point, DR_TABLE)


# ---------- 書き戻し ----------

def copy_back(args) -> None:
    src_region = region_of(args.from_region)
    assert_drill_table(args.source, src_region, allow_main=False)
    target = out("primary", "TableName")
    assert_drill_table(target, PRIMARY_REGION)
    src_items = {str(i["id"]): i for i in scan_all(args.source, src_region)}
    dst_hash = {str(i["id"]): item_hash(i) for i in scan_all(target, PRIMARY_REGION)}
    missing = [k for k in src_items if k not in dst_hash]
    changed = [k for k in src_items if k in dst_hash and dst_hash[k] != item_hash(src_items[k])]
    if args.only_missing:
        changed = []
    print(f"{args.source}（{src_region}） → {target}（{PRIMARY_REGION}）")
    print(f"  本番にない予約     : {len(missing)} 件（書き戻す）")
    print(f"  本番と中身が違う予約: {len(changed)} 件（{'書き戻す' if not args.only_missing else '今回は書き戻さない'}）")
    print(f"  本番にだけある予約 : {len([k for k in dst_hash if k not in src_items])} 件（触らない）")
    if not missing and not changed:
        print("書き戻すものはありません。")
        return
    if not confirm(args.yes, "書き戻す"):
        return
    table = boto3.resource("dynamodb", region_name=PRIMARY_REGION).Table(target)
    with table.batch_writer(overwrite_by_pkeys=["id"]) as bw:
        for k in missing + changed:
            bw.put_item(Item=src_items[k])
    append_log("restore-log", {"kind": "copy-back", "source": args.source, "sourceRegion": src_region,
                               "written": len(missing) + len(changed), "finishedAt": iso(now_utc())})
    print(f"{len(missing) + len(changed)} 件を書き戻しました。次は: python verify.py table")


def drop(args) -> None:
    region = region_of(args.region)
    if args.name == MAIN_TABLE:
        sys.exit("安全装置：本番のテーブルは消せません。")
    assert_drill_table(args.name, region, allow_main=False)
    print(f"予定: テーブル {args.name}（{region}）を削除")
    if not confirm(args.yes, "削除する"):
        return
    boto3.client("dynamodb", region_name=region).delete_table(TableName=args.name)
    print("削除を始めました（1 分ほどで消えます）")


# ---------- S3 ----------

def _site_bucket():
    bucket = out("primary", "SiteBucketName")
    region = assert_drill_bucket(bucket)
    return bucket, boto3.client("s3", region_name=region)


def s3_undelete(args) -> None:
    bucket, s3 = _site_bucket()
    markers = []
    for page in s3.get_paginator("list_object_versions").paginate(Bucket=bucket, Prefix=args.prefix):
        markers += [m for m in page.get("DeleteMarkers", []) if m.get("IsLatest")]
    if not markers:
        print("消されたファイル（いちばん新しいのが削除マーカーのもの）はありません。")
        return
    for m in markers:
        print(f"  予定: {m['Key']} の削除マーカー（{jst(m['LastModified'])}）を消して、1 つ前のバージョンに戻す")
    if not confirm(args.yes, "戻す"):
        return
    for m in markers:
        s3.delete_object(Bucket=bucket, Key=m["Key"], VersionId=m["VersionId"])
    append_log("restore-log", {"kind": "s3-undelete", "bucket": bucket, "count": len(markers),
                               "finishedAt": iso(now_utc())})
    print(f"{len(markers)} 個のファイルを元に戻しました。次は: python verify.py bucket")


def s3_rollback(args) -> None:
    bucket, s3 = _site_bucket()
    versions = s3.list_object_versions(Bucket=bucket, Prefix=args.key).get("Versions", [])
    versions = sorted([v for v in versions if v["Key"] == args.key], key=lambda v: v["LastModified"], reverse=True)
    if len(versions) < 2:
        sys.exit(f"{args.key} には、戻せる古いバージョンがありません。")
    print(f"{args.key} のバージョン（新しい順）:")
    for v in versions[:5]:
        print(f"  {jst(v['LastModified'])}  {v['Size']:6} バイト  {v['VersionId'][:16]}…{'  ← いま' if v['IsLatest'] else ''}")
    prev = versions[1]
    print(f"予定: {jst(prev['LastModified'])} のバージョンを、いまのバージョンとしてコピーする")
    if not confirm(args.yes, "戻す"):
        return
    s3.copy_object(Bucket=bucket, Key=args.key,
                   CopySource={"Bucket": bucket, "Key": args.key, "VersionId": prev["VersionId"]})
    append_log("restore-log", {"kind": "s3-rollback", "bucket": bucket, "key": args.key,
                               "finishedAt": iso(now_utc())})
    print("戻しました（古いバージョンをコピーしたので、壊れたバージョンも履歴に残っています）。")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pitr")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--before-break", action="store_true", help="break.py の事故の直前に戻す")
    g.add_argument("--time", help="戻す時刻（例: 2026-12-15T10:30:00。時差なしは日本時間）")
    g.add_argument("--minutes-ago", type=int, default=10)
    p = sub.add_parser("backup")
    p.add_argument("--region", choices=["tokyo", "osaka"], default="tokyo")
    p.add_argument("--recovery-point", default="latest")
    p.add_argument("--target", help="リストア先のテーブル名（省略すると restored-日時）")
    p = sub.add_parser("to-osaka")
    p.add_argument("--recovery-point", default="latest")
    p = sub.add_parser("copy-back")
    p.add_argument("--from", dest="source", required=True)
    p.add_argument("--from-region", default="tokyo")
    p.add_argument("--only-missing", action="store_true", help="本番にない予約だけを書き戻す")
    p.add_argument("--yes", action="store_true")
    p = sub.add_parser("drop")
    p.add_argument("--name", required=True)
    p.add_argument("--region", default="tokyo")
    p.add_argument("--yes", action="store_true")
    p = sub.add_parser("s3-undelete")
    p.add_argument("--prefix", default="")
    p.add_argument("--yes", action="store_true")
    p = sub.add_parser("s3-rollback")
    p.add_argument("--key", default="index.html")
    p.add_argument("--yes", action="store_true")
    args = ap.parse_args()
    {"pitr": pitr, "backup": backup_cmd, "to-osaka": to_osaka, "copy-back": copy_back, "drop": drop,
     "s3-undelete": s3_undelete, "s3-rollback": s3_rollback}[args.cmd](args)


if __name__ == "__main__":
    main()
