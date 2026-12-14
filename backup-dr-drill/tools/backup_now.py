"""AWS Backup で、予約のテーブルを「いま」バックアップする（オンデマンドのバックアップ）。

    python backup_now.py start              # 東京のボールトにバックアップ（終わるまで待つ）
    python backup_now.py start --copy       # 終わったら、大阪のボールトへコピーする
    python backup_now.py list               # 東京・大阪のボールトのリカバリーポイントを見る
    python backup_now.py jobs               # 最近のバックアップ・コピーのジョブを見る

バックアップは --days 日（既定 2 日）で自動で消えるようにしています（費用を抑えるため）。
"""
import argparse
import time

import boto3

from common import (DR_REGION, PRIMARY_REGION, VAULTS, append_log, iso, jst, now_utc, out)

POLL = 15


def _wait(describe, label: str) -> dict:
    """ジョブが終わるまで待ち、状態を表示する。"""
    started = time.time()
    last = None
    while True:
        job = describe()
        state = job.get("State")
        if state != last:
            pct = job.get("PercentDone", "")
            print(f"  {time.strftime('%H:%M:%S')}  {label}: {state} {pct and f'({pct}%)'}")
            last = state
        if state in ("COMPLETED", "FAILED", "ABORTED", "EXPIRED", "PARTIAL"):
            print(f"  かかった時間: {int(time.time() - started)} 秒")
            if state != "COMPLETED":
                print(f"  理由: {job.get('StatusMessage', '（なし）')}")
            return job
        time.sleep(POLL)


def start(args) -> None:
    backup = boto3.client("backup", region_name=PRIMARY_REGION)
    table_arn = out("primary", "TableArn")
    role_arn = out("primary", "BackupRoleArn")
    vault = out("primary", "VaultName")
    t0 = now_utc()
    res = backup.start_backup_job(
        BackupVaultName=vault,
        ResourceArn=table_arn,
        IamRoleArn=role_arn,
        Lifecycle={"DeleteAfterDays": args.days},
        RecoveryPointTags={"Project": "backup-dr-drill", "Kind": "on-demand"},
    )
    job_id = res["BackupJobId"]
    print(f"バックアップのジョブを始めました: {job_id}")
    job = _wait(lambda: backup.describe_backup_job(BackupJobId=job_id), "バックアップ")
    if job["State"] != "COMPLETED":
        return
    rp_arn = job["RecoveryPointArn"]
    print(f"リカバリーポイント: {rp_arn}")
    entry = {"kind": "backup", "startedAt": iso(t0), "recoveryPointArn": rp_arn,
             "creationDate": iso(job["CreationDate"]), "vault": vault}
    append_log("backup-log", entry)

    if not args.copy:
        print("\n大阪へコピーするには --copy を付けて、もう一度実行するか、04 章の手順でコンソールからコピーします。")
        return
    print("\n大阪のボールトへコピーします（クロスリージョンコピー）")
    copy = backup.start_copy_job(
        RecoveryPointArn=rp_arn,
        SourceBackupVaultName=vault,
        DestinationBackupVaultArn=out("primary", "DrVaultArn"),
        IamRoleArn=role_arn,
        Lifecycle={"DeleteAfterDays": args.days},
    )
    copy_id = copy["CopyJobId"]

    def describe_copy():
        j = backup.describe_copy_job(CopyJobId=copy_id)["CopyJob"]
        return j

    job = _wait(describe_copy, "コピー")
    if job.get("State") == "COMPLETED":
        print(f"大阪のリカバリーポイント: {job.get('DestinationRecoveryPointArn')}")
        append_log("backup-log", {"kind": "copy", "sourceRecoveryPointArn": rp_arn,
                                  "destinationRecoveryPointArn": job.get("DestinationRecoveryPointArn"),
                                  "creationDate": entry["creationDate"], "finishedAt": iso(now_utc())})


def recovery_points(region: str, vault: str) -> list:
    backup = boto3.client("backup", region_name=region)
    points = []
    for page in backup.get_paginator("list_recovery_points_by_backup_vault").paginate(BackupVaultName=vault):
        points.extend(page.get("RecoveryPoints", []))
    return sorted(points, key=lambda p: p["CreationDate"], reverse=True)


def list_points(args) -> None:
    for name, region in (("tokyo", PRIMARY_REGION), ("osaka", DR_REGION)):
        vault = VAULTS[name]
        print(f"■ {vault}（{region}）")
        try:
            points = recovery_points(region, vault)
        except Exception as e:  # ボールトがまだない場合など
            print(f"  読めません: {e}")
            continue
        if not points:
            print("  リカバリーポイントはありません")
        for p in points:
            delete_at = p.get("CalculatedLifecycle", {}).get("DeleteAt")
            print(f"  {jst(p['CreationDate'])}  {p['Status']:10} {p.get('ResourceType', ''):9}"
                  f" 自動削除 {jst(delete_at) if delete_at else '-':14}  …{p['RecoveryPointArn'][-24:]}")


def jobs(args) -> None:
    backup = boto3.client("backup", region_name=PRIMARY_REGION)
    print("■ バックアップのジョブ（東京・新しい順）")
    for j in backup.list_backup_jobs(MaxResults=10).get("BackupJobs", []):
        print(f"  {jst(j['CreationDate'])}  {j['State']:10} {j.get('ResourceType', ''):9} {j.get('BackupVaultName', '')}")
    print("■ コピーのジョブ（東京から・新しい順）")
    for j in backup.list_copy_jobs(MaxResults=10).get("CopyJobs", []):
        print(f"  {jst(j['CreationDate'])}  {j['State']:10} → …{j.get('DestinationBackupVaultArn', '')[-30:]}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("start")
    p.add_argument("--copy", action="store_true", help="終わったら大阪へコピーする")
    p.add_argument("--days", type=int, default=2, help="何日で自動で消すか（1 以上）")
    sub.add_parser("list")
    sub.add_parser("jobs")
    args = ap.parse_args()
    {"start": start, "list": list_points, "jobs": jobs}[args.cmd](args)


if __name__ == "__main__":
    main()
