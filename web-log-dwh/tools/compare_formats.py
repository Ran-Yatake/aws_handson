"""JSON と Parquet を比べる（06 章で使う）。

1. S3 に保存されたファイルの合計サイズとファイル数を、json/ と parquet/ で比べる
2. 同じ SQL を access_logs_json と access_logs_parquet に対して Athena で実行し、
   スキャン量・実行時間・料金の目安を表にする

使い方:
    python compare_formats.py                       # サイズの比較 + 全クエリの比較
    python compare_formats.py --sizes-only          # サイズの比較だけ（Athena を使わないので無料）
    python compare_formats.py --price-per-tb 5.0    # 1 TB スキャンあたりの単価（USD）を指定して料金の目安も出す

単価は変わることがあるので、Athena の料金ページで東京リージョンの値を確認して指定してください。
"""

import argparse
import time

import boto3

# {table} の部分を access_logs_json / access_logs_parquet に置き換えて実行する
QUERIES = [
    ("Q1 全件数", "SELECT count(*) FROM {table}"),
    ("Q2 ステータス別の件数", "SELECT status, count(*) AS n FROM {table} GROUP BY status ORDER BY n DESC"),
    ("Q3 1 列だけの集計（応答時間の平均）", "SELECT page_type, avg(response_ms) AS avg_ms FROM {table} GROUP BY page_type"),
    ("Q4 1 日だけに絞る（パーティション）", "SELECT count(DISTINCT visitor_id) AS uu FROM {table} WHERE dt = '{day}'"),
    ("Q5 全列を取り出す", "SELECT * FROM {table} WHERE status >= 500 LIMIT 100"),
]
TABLES = ["access_logs_json", "access_logs_parquet"]
MIN_BYTES = 10 * 1024 * 1024  # Athena は 1 クエリあたり最低 10 MB ぶんの料金がかかる


def human(n):
    for unit in ["B", "KB", "MB", "GB"]:
        if n < 1024:
            return f"{n:,.1f} {unit}"
        n /= 1024
    return f"{n:,.1f} TB"


def s3_sizes(s3, bucket):
    print(f"■ S3 のファイルサイズ（s3://{bucket}/）")
    print(f"{'フォルダ':<10}{'ファイル数':>10}{'合計サイズ':>16}")
    sizes = {}
    for prefix in ["json/", "parquet/"]:
        count, total = 0, 0
        for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefix):
            for obj in page.get("Contents", []):
                count += 1
                total += obj["Size"]
        sizes[prefix] = total
        print(f"{prefix:<10}{count:>10,}{human(total):>16}")
    if sizes["parquet/"]:
        print(f"→ Parquet は JSON の約 1/{sizes['json/'] / sizes['parquet/']:.1f} の大きさです")
    print()


def run(athena, sql, workgroup, database):
    qid = athena.start_query_execution(
        QueryString=sql, WorkGroup=workgroup, QueryExecutionContext={"Database": database}
    )["QueryExecutionId"]
    while True:
        q = athena.get_query_execution(QueryExecutionId=qid)["QueryExecution"]
        state = q["Status"]["State"]
        if state in ("SUCCEEDED", "FAILED", "CANCELLED"):
            break
        time.sleep(1)
    if state != "SUCCEEDED":
        raise RuntimeError(f"{state}: {q['Status'].get('StateChangeReason', '')}")
    st = q["Statistics"]
    return st["DataScannedInBytes"], st["EngineExecutionTimeInMillis"]


def busiest_day(athena, workgroup, database):
    """いちばん行数の多い日付（Q4 で使う）"""
    qid = athena.start_query_execution(
        QueryString="SELECT dt FROM access_logs_parquet GROUP BY dt ORDER BY count(*) DESC LIMIT 1",
        WorkGroup=workgroup,
        QueryExecutionContext={"Database": database},
    )["QueryExecutionId"]
    while athena.get_query_execution(QueryExecutionId=qid)["QueryExecution"]["Status"]["State"] in ("QUEUED", "RUNNING"):
        time.sleep(1)
    rows = athena.get_query_results(QueryExecutionId=qid)["ResultSet"]["Rows"]
    return rows[1]["Data"][0]["VarCharValue"]


def main():
    parser = argparse.ArgumentParser(description="JSON と Parquet のサイズ・スキャン量・速度を比べます")
    parser.add_argument("--bucket", default=None, help="データのバケット名（既定: weblog-dwh-data-<アカウントID>）")
    parser.add_argument("--workgroup", default="weblog-dwh-wg")
    parser.add_argument("--database", default="weblog_db")
    parser.add_argument("--price-per-tb", type=float, default=None, help="Athena の 1 TB スキャンあたりの単価（USD）")
    parser.add_argument("--sizes-only", action="store_true", help="S3 のサイズの比較だけを行う")
    parser.add_argument("--region", default=None)
    args = parser.parse_args()

    session = boto3.Session(region_name=args.region)
    bucket = args.bucket or f"weblog-dwh-data-{session.client('sts').get_caller_identity()['Account']}"
    s3_sizes(session.client("s3"), bucket)
    if args.sizes_only:
        return

    athena = session.client("athena")
    day = busiest_day(athena, args.workgroup, args.database)
    print(f"■ Athena のクエリ比較（Q4 は dt = '{day}'）")
    header = f"{'クエリ':<34}{'テーブル':<22}{'スキャン量':>14}{'実行時間':>10}"
    if args.price_per_tb:
        header += f"{'料金の目安':>14}"
    print(header)
    for title, template in QUERIES:
        for table in TABLES:
            sql = template.format(table=table, day=day)
            scanned, ms = run(athena, sql, args.workgroup, args.database)
            line = f"{title:<34}{table:<22}{human(scanned):>14}{ms / 1000:>9.2f}s"
            if args.price_per_tb:
                billed = max(scanned, MIN_BYTES)  # 最低 10 MB
                line += f"{billed / 1024 ** 4 * args.price_per_tb:>13.6f}$"
            print(line)
    print()
    print("※ 実行時間は混み具合によって毎回変わります。2〜3 回実行して比べてみましょう。")
    if args.price_per_tb:
        print("※ 料金の目安は「スキャン量（最低 10 MB）× 単価」で計算した参考値です。")


if __name__ == "__main__":
    main()
