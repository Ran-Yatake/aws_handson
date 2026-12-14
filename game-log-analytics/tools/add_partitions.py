"""S3 の raw/dt=YYYY-MM-DD/ フォルダを調べて、Glue の外部テーブルにパーティションとしてまとめて登録する。

Redshift の ALTER TABLE ... ADD PARTITION を日付の数だけ書く代わりに使う（06 章）。
すでに登録済みの日付はスキップするので、何度実行してもよい。

使い方:
    python add_partitions.py --bucket game-log-lake-123456789012
"""

import argparse

import boto3

DATABASE = "game_log_raw"
TABLE = "raw_events"


def main():
    parser = argparse.ArgumentParser(description="S3 の日付フォルダを Glue のパーティションに登録します")
    parser.add_argument("--bucket", required=True, help="データレイクの S3 バケット名（LakeBucketName）")
    parser.add_argument("--region", default=None, help="リージョン（省略時は AWS CLI の設定を使う）")
    args = parser.parse_args()

    s3 = boto3.client("s3", region_name=args.region)
    glue = boto3.client("glue", region_name=args.region)

    # S3 にある日付フォルダの一覧
    dates = []
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=args.bucket, Prefix="raw/", Delimiter="/"):
        for p in page.get("CommonPrefixes", []):
            folder = p["Prefix"]  # raw/dt=2026-12-08/
            if folder.startswith("raw/dt="):
                dates.append(folder[len("raw/dt=") : -1])

    # Glue に登録済みの日付
    registered = set()
    for page in glue.get_paginator("get_partitions").paginate(DatabaseName=DATABASE, TableName=TABLE):
        for part in page["Partitions"]:
            registered.add(part["Values"][0])

    new_dates = [d for d in sorted(dates) if d not in registered]
    print(f"S3 の日付フォルダ: {len(dates)} 個 / 登録済み: {len(registered)} 個 / 新しく登録: {len(new_dates)} 個")
    if not new_dates:
        return

    # テーブルの定義（列・形式）をコピーして、場所だけ日付フォルダに変える
    sd = glue.get_table(DatabaseName=DATABASE, Name=TABLE)["Table"]["StorageDescriptor"]
    inputs = []
    for d in new_dates:
        part_sd = dict(sd)
        part_sd["Location"] = f"s3://{args.bucket}/raw/dt={d}/"
        inputs.append({"Values": [d], "StorageDescriptor": part_sd})

    for i in range(0, len(inputs), 100):  # 1 回 100 件まで
        result = glue.batch_create_partition(
            DatabaseName=DATABASE, TableName=TABLE, PartitionInputList=inputs[i : i + 100]
        )
        for err in result.get("Errors", []):
            print(f"! {err['PartitionValues']} {err['ErrorDetail']['ErrorMessage']}")
    for d in new_dates:
        print(f"登録: dt={d}")


if __name__ == "__main__":
    main()
