"""tools/ のスクリプトが使う共通の部品。

- スタックの出力（テーブル名・バケット名・ボールト名など）を読む
- 教材のリソースかどうかを確かめる「安全装置」
- 訓練の記録（tools/.drill/ の JSON）を読み書きする
- 表示用の小さな関数

    python common.py            # 3 つのスタックの出力を一覧で表示する
"""
import functools
import hashlib
import json
import os
import sys
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

PROJECT = "backup-dr-drill"
TAG_KEY, TAG_VALUE = "Project", PROJECT
PRIMARY_REGION = os.environ.get("DRILL_PRIMARY_REGION", "ap-northeast-1")
DR_REGION = os.environ.get("DRILL_DR_REGION", "ap-northeast-3")
REGIONS = {"tokyo": PRIMARY_REGION, "osaka": DR_REGION}

STACKS = {
    "primary": ("BackupDrDrillPrimaryStack", PRIMARY_REGION),
    "dr": ("BackupDrDrillDrStack", DR_REGION),
    "dns": ("BackupDrDrillDnsStack", DR_REGION),
}

# 安全装置：tools/ が書き換え・削除してよいテーブル名の決まり
MAIN_TABLE = f"{PROJECT}-reservations"
RESTORED_PREFIX = f"{PROJECT}-reservations-restored-"
DR_TABLE = f"{PROJECT}-reservations-dr"
VAULTS = {"tokyo": f"{PROJECT}-tokyo-vault", "osaka": f"{PROJECT}-osaka-vault"}

JST = timezone(timedelta(hours=9))

# Windows のコンソール（cp932）で表示できない文字があっても、止まらずに「?」で表示する
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(errors="replace")
    except (AttributeError, ValueError):
        pass
DRILL_DIR = Path(__file__).resolve().parent / ".drill"


# ---------- スタックの出力 ----------

@functools.lru_cache(maxsize=None)
def outputs(which: str = "primary", required: bool = True) -> dict:
    name, region = STACKS[which]
    cfn = boto3.client("cloudformation", region_name=region)
    try:
        stack = cfn.describe_stacks(StackName=name)["Stacks"][0]
    except ClientError as e:
        if not required:
            return {}
        sys.exit(f"スタック {name}（{region}）が見つかりません（{e.response['Error']['Code']}）。"
                 f"デプロイが終わっているか確認してください。")
    return {o["OutputKey"]: o["OutputValue"] for o in stack.get("Outputs", [])}


def out(which: str, key: str) -> str:
    try:
        return outputs(which)[key]
    except KeyError:
        sys.exit(f"スタック {STACKS[which][0]} の出力に {key} がありません。")


def region_of(name: str) -> str:
    """'tokyo' / 'osaka' またはリージョン名を、リージョン名にする。"""
    return REGIONS.get(name, name)


# ---------- 安全装置 ----------

def assert_drill_table(table_name: str, region: str, allow_main: bool = True) -> None:
    """教材のテーブルでなければ止める（名前の決まり + Project タグ）。"""
    ok_name = (
        (allow_main and table_name == MAIN_TABLE and region == PRIMARY_REGION)
        or table_name.startswith(RESTORED_PREFIX)
        or (table_name == DR_TABLE and region == DR_REGION)
    )
    if not ok_name:
        sys.exit(f"安全装置：{table_name}（{region}）は教材のテーブルの名前の決まりに合いません。中止します。")
    ddb = boto3.client("dynamodb", region_name=region)
    try:
        arn = ddb.describe_table(TableName=table_name)["Table"]["TableArn"]
    except ClientError as e:
        sys.exit(f"テーブル {table_name}（{region}）を読めません：{e.response['Error']['Code']}")
    if table_name == MAIN_TABLE:
        tags = {t["Key"]: t["Value"] for t in ddb.list_tags_of_resource(ResourceArn=arn).get("Tags", [])}
        if tags.get(TAG_KEY) != TAG_VALUE:
            sys.exit(f"安全装置：{table_name} に {TAG_KEY}={TAG_VALUE} のタグがありません。中止します。")


def assert_drill_bucket(bucket: str) -> str:
    """教材のバケットでなければ止める。バケットのリージョンを返す。"""
    if not bucket.startswith(f"{PROJECT}-site-"):
        sys.exit(f"安全装置：{bucket} は教材のバケットではありません。中止します。")
    s3 = boto3.client("s3", region_name=PRIMARY_REGION)
    try:
        loc = s3.get_bucket_location(Bucket=bucket).get("LocationConstraint") or "us-east-1"
        tags = {t["Key"]: t["Value"] for t in
                boto3.client("s3", region_name=loc).get_bucket_tagging(Bucket=bucket).get("TagSet", [])}
    except ClientError as e:
        sys.exit(f"バケット {bucket} を確かめられません：{e.response['Error']['Code']}")
    if tags.get(TAG_KEY) != TAG_VALUE:
        sys.exit(f"安全装置：{bucket} に {TAG_KEY}={TAG_VALUE} のタグがありません。中止します。")
    return loc


def confirm(yes: bool, what: str) -> bool:
    """--yes がなければ予定だけ表示して False を返す。"""
    if yes:
        return True
    print(f"\n（予定だけ表示しました）実際に{what}には --yes を付けて実行してください。")
    return False


# ---------- 訓練の記録 ----------

def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds")


def jst(dt) -> str:
    if isinstance(dt, str):
        dt = datetime.fromisoformat(dt)
    return dt.astimezone(JST).strftime("%m/%d %H:%M:%S")


def load_record(name: str, default=None):
    path = DRILL_DIR / f"{name}.json"
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def save_record(name: str, data) -> Path:
    DRILL_DIR.mkdir(exist_ok=True)
    path = DRILL_DIR / f"{name}.json"
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    return path


def append_log(name: str, entry: dict) -> None:
    data = load_record(name, default=[])
    data.append(entry)
    save_record(name, data)


# ---------- テーブルの中身の比較 ----------

def _plain(o):
    if isinstance(o, Decimal):
        return int(o) if o == o.to_integral_value() else float(o)
    if isinstance(o, dict):
        return {k: _plain(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_plain(v) for v in o]
    if isinstance(o, set):
        return sorted(_plain(v) for v in o)
    return o


def item_hash(item: dict) -> str:
    text = json.dumps(_plain(item), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def scan_all(table_name: str, region: str) -> list:
    table = boto3.resource("dynamodb", region_name=region).Table(table_name)
    items, kwargs = [], {}
    while True:
        res = table.scan(**kwargs)
        items.extend(res.get("Items", []))
        if "LastEvaluatedKey" not in res:
            return items
        kwargs["ExclusiveStartKey"] = res["LastEvaluatedKey"]


def table_fingerprint(table_name: str, region: str) -> dict:
    """件数・1 件ごとのハッシュ・全体のチェックサムを作る。"""
    hashes = {str(it["id"]): item_hash(it) for it in scan_all(table_name, region)}
    whole = hashlib.sha256("".join(f"{k}:{hashes[k]}" for k in sorted(hashes)).encode()).hexdigest()
    return {"table": table_name, "region": region, "count": len(hashes),
            "checksum": whole[:16], "items": hashes, "takenAt": iso(now_utc())}


def bucket_fingerprint(bucket: str, region: str) -> dict:
    s3 = boto3.client("s3", region_name=region)
    objects = {}
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket):
        for o in page.get("Contents", []):
            objects[o["Key"]] = o["ETag"].strip('"')
    whole = hashlib.sha256("".join(f"{k}:{objects[k]}" for k in sorted(objects)).encode()).hexdigest()
    return {"bucket": bucket, "region": region, "count": len(objects),
            "checksum": whole[:16], "objects": objects, "takenAt": iso(now_utc())}


def mask_account(account: str) -> str:
    return "********" + account[-4:] if account else "?"


if __name__ == "__main__":
    for which in STACKS:
        name, region = STACKS[which]
        print(f"■ {name}（{region}）")
        o = outputs(which, required=False)
        if not o:
            print("  （まだありません）")
        for k, v in sorted(o.items()):
            print(f"  {k:22} {v}")
