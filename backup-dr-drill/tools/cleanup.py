"""後片付けの補助（08 章）。cdk destroy の「前に」実行します。

    python cleanup.py          # 片付けるものを表示するだけ（何も消しません）
    python cleanup.py --yes    # 実際に片付ける

片付けるもの:
  1. 東京・大阪のバックアップボールトの中の **リカバリーポイント**
     （残っているとボールトを削除できず、cdk destroy が DELETE_FAILED になる）
  2. restore.py で作った **テーブル**（CloudFormation の管理の外なので、cdk destroy では消えない）
       東京: backup-dr-drill-reservations-restored-*   大阪: backup-dr-drill-reservations-dr
  3. 擬似障害のスイッチを off に戻す（スタックが残っている場合）

安全装置：教材のボールト（名前が決まっている）・教材の名前のテーブルにしか触れません。
"""
import argparse
import time

import boto3
from botocore.exceptions import ClientError

from common import (DR_REGION, DR_TABLE, PRIMARY_REGION, RESTORED_PREFIX, VAULTS, confirm, jst,
                    outputs)


def recovery_points(region: str, vault: str) -> list:
    backup = boto3.client("backup", region_name=region)
    points = []
    try:
        for page in backup.get_paginator("list_recovery_points_by_backup_vault").paginate(BackupVaultName=vault):
            points.extend(page.get("RecoveryPoints", []))
    except ClientError as e:
        if e.response["Error"]["Code"] in ("ResourceNotFoundException", "AccessDeniedException"):
            return []
        raise
    return points


def leftover_tables() -> list:
    found = []
    ddb = boto3.client("dynamodb", region_name=PRIMARY_REGION)
    for page in ddb.get_paginator("list_tables").paginate():
        found += [(n, PRIMARY_REGION) for n in page["TableNames"] if n.startswith(RESTORED_PREFIX)]
    try:
        boto3.client("dynamodb", region_name=DR_REGION).describe_table(TableName=DR_TABLE)
        found.append((DR_TABLE, DR_REGION))
    except ClientError:
        pass
    return found


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--yes", action="store_true", help="実際に片付ける")
    args = ap.parse_args()

    plan_points = []
    for key, region in (("tokyo", PRIMARY_REGION), ("osaka", DR_REGION)):
        vault = VAULTS[key]
        for p in recovery_points(region, vault):
            plan_points.append((region, vault, p))
            print(f"予定: リカバリーポイントを削除  {vault}  {jst(p['CreationDate'])} 作成  状態 {p['Status']}")
    tables = leftover_tables()
    for name, region in tables:
        print(f"予定: テーブルを削除  {name}（{region}）")
    switch = outputs("primary", required=False).get("MaintenanceParam")
    if switch:
        print(f"予定: 擬似障害のスイッチ {switch} を off にする")

    if not plan_points and not tables:
        print("片付けるもの（リカバリーポイント・リストアしたテーブル）はありません。cdk destroy に進めます。")
        if not switch:
            return
    if not confirm(args.yes, "片付ける"):
        return

    for region, vault, p in plan_points:
        if p["Status"] == "DELETING":
            continue
        if p["Status"] == "CREATING":
            print(f"  あとで: {vault} のリカバリーポイントは作成中です。終わってから、もう一度実行してください。")
            continue
        try:
            boto3.client("backup", region_name=region).delete_recovery_point(
                BackupVaultName=vault, RecoveryPointArn=p["RecoveryPointArn"])
            print(f"  削除を始めました: {vault} …{p['RecoveryPointArn'][-20:]}")
        except ClientError as e:
            print(f"  失敗: {vault} …{p['RecoveryPointArn'][-20:]}  {e.response['Error']['Code']}: "
                  f"{e.response['Error'].get('Message', '')[:120]}")
    for name, region in tables:
        try:
            boto3.client("dynamodb", region_name=region).delete_table(TableName=name)
            print(f"  削除を始めました: {name}（{region}）")
        except ClientError as e:
            print(f"  失敗: {name}  {e.response['Error']['Code']}")
    if switch:
        boto3.client("ssm", region_name=PRIMARY_REGION).put_parameter(
            Name=switch, Value="off", Type="String", Overwrite=True)
        print("  擬似障害のスイッチを off にしました")

    # リカバリーポイントの削除は非同期。ボールトが空になるまで待つ
    print("\nボールトが空になるのを待っています（数十秒から数分）…")
    for _ in range(40):
        left = sum(len(recovery_points(r, VAULTS[k])) for k, r in (("tokyo", PRIMARY_REGION), ("osaka", DR_REGION)))
        if left == 0:
            print("ボールトは空になりました。08 章の cdk destroy に進めます。")
            return
        print(f"  {time.strftime('%H:%M:%S')}  残り {left} 個")
        time.sleep(15)
    print("まだ残っています。数分待ってから python cleanup.py を実行し、状態を確かめてください。")


if __name__ == "__main__":
    main()
