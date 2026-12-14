"""CloudWatch Logs Insights のクエリを、名前で実行する（06 章）。

    python logs_query.py errors              # 直近 15 分のエラー（3 つのサービスすべて）
    python logs_query.py errors --minutes 60
    python logs_query.py slow                # 遅かったリクエスト（パスごとの平均・最大）
    python logs_query.py by-type             # エラーの種類ごとの数
    python logs_query.py trace 1-xxxxxxxx-...  # 1 つのトレース ID のログを、サービスをまたいで時刻順に
    python logs_query.py show errors         # クエリの中身を表示する（コンソールに貼り付けて使える）

同じクエリは、コンソールの CloudWatch → Logs Insights にも貼り付けて使えます。
"""
import argparse
import time

import boto3

from stack_outputs import REGION, get

logs = boto3.client("logs", region_name=REGION)

QUERIES = {
    # エラー（status 500 以上、または level が ERROR）を新しい順に
    "errors": """fields @timestamp, service, status, path, msg, error, reason, traceId
| filter level = "ERROR" or status >= 500
| sort @timestamp desc
| limit 30""",
    # パスごとの応答時間（遅い順）
    "slow": """filter msg = "request"
| stats count(*) as requests, avg(durationMs) as avgMs, pct(durationMs, 95) as p95Ms, max(durationMs) as maxMs by service, path
| sort p95Ms desc""",
    # エラーの種類ごとの数（どのサービスの、どんなエラーが多いか）
    "by-type": """filter level = "ERROR" or level = "WARN"
| stats count(*) as n by service, msg, errorType, reason
| sort n desc
| limit 20""",
    # 1 つのトレースに関係するログ（サービスをまたいで、時刻順）
    "trace": """fields @timestamp, service, task, az, level, msg, path, status, durationMs, reason, error
| filter traceId = "{trace_id}"
| sort @timestamp asc""",
}


def run(query: str, minutes: int) -> None:
    groups = [get("storefrontLogGroup"), get("ordersLogGroup"), get("inventoryLogGroup")]
    end = int(time.time())
    q = logs.start_query(logGroupNames=groups, startTime=end - minutes * 60, endTime=end, queryString=query)
    while True:
        res = logs.get_query_results(queryId=q["queryId"])
        if res["status"] in ("Complete", "Failed", "Cancelled", "Timeout"):
            break
        time.sleep(1)
    if res["status"] != "Complete":
        raise SystemExit(f"クエリが {res['status']} で終わりました")
    rows = res.get("results", [])
    if not rows:
        print("（該当するログはありませんでした）")
    for row in rows:
        fields = {f["field"]: f["value"] for f in row if not f["field"].startswith("@ptr")}
        print("  ".join(f"{k}={v}" for k, v in fields.items()))
    stats = res.get("statistics", {})
    print(f"\n（{len(rows)} 行・調べたログ {int(stats.get('recordsScanned', 0))} 行・{stats.get('bytesScanned', 0) / 1e6:.2f} MB）")


def main() -> None:
    parser = argparse.ArgumentParser(description="Logs Insights のクエリを実行する")
    parser.add_argument("name", choices=sorted(QUERIES) + ["show"])
    parser.add_argument("arg", nargs="?", help="trace のときはトレース ID、show のときはクエリの名前")
    parser.add_argument("--minutes", type=int, default=15, help="何分前から調べるか")
    args = parser.parse_args()
    if args.name == "show":
        print(QUERIES.get(args.arg or "", f"クエリの名前を指定してください: {sorted(QUERIES)}"))
        return
    query = QUERIES[args.name]
    if args.name == "trace":
        if not args.arg:
            raise SystemExit("トレース ID を指定してください（例: 1-6751a2b3-0123456789abcdef01234567）")
        query = query.replace("{trace_id}", args.arg.replace('"', ""))
    run(query, args.minutes)


if __name__ == "__main__":
    main()
