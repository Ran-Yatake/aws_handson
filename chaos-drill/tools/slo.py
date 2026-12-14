"""Application Signals の SLO（サービスレベル目標）を作る・見る・消す（04 章）。

    python slo.py services      # Application Signals が見つけたサービスと操作の一覧
    python slo.py create        # storefront の「GET /api/products」に SLO を 2 つ作る
    python slo.py show          # 達成率と、エラーバジェットの残り
    python slo.py delete        # この教材で作った SLO を消す（08 章）

SLO は CDK のスタックの外で作るので、cdk destroy では消えません。08 章で必ず delete してください。
"""
import argparse
import datetime as dt

import boto3

from stack_outputs import REGION

signals = boto3.client("application-signals", region_name=REGION)

SERVICE = "storefront"
OPERATION_HINT = "/api/products"
SLO_AVAILABILITY = "chaos-drill-products-availability"
SLO_LATENCY = "chaos-drill-products-latency"


def window():
    end = dt.datetime.now(dt.timezone.utc)
    return end - dt.timedelta(hours=3), end


def find_services() -> list[dict]:
    start, end = window()
    out = []
    for page in signals.get_paginator("list_services").paginate(StartTime=start, EndTime=end):
        out += page.get("ServiceSummaries", [])
    return out


def find_storefront() -> tuple[dict, str]:
    services = [s for s in find_services() if s["KeyAttributes"].get("Name") == SERVICE]
    if not services:
        raise SystemExit(
            "Application Signals に storefront がまだ見つかりません。\n"
            "load.py でアクセスを 5〜10 分流してから、もう一度実行してください（04 章）。"
        )
    key = services[0]["KeyAttributes"]
    start, end = window()
    ops = signals.list_service_operations(StartTime=start, EndTime=end, KeyAttributes=key).get("ServiceOperations", [])
    names = [o["Name"] for o in ops if OPERATION_HINT in o["Name"] and o["Name"].startswith("GET")]
    if not names:
        raise SystemExit(f"操作「GET {OPERATION_HINT}」がまだ見つかりません。見つかった操作: {[o['Name'] for o in ops]}")
    return key, names[0]


def cmd_services() -> None:
    start, end = window()
    for s in find_services():
        key = s["KeyAttributes"]
        print(f"■ {key.get('Name')}  （Type={key.get('Type')}, Environment={key.get('Environment')}）")
        if key.get("Type") != "Service":
            continue
        ops = signals.list_service_operations(StartTime=start, EndTime=end, KeyAttributes=key).get("ServiceOperations", [])
        for o in ops:
            print(f"    操作: {o['Name']}")


def cmd_create() -> None:
    key, operation = find_storefront()
    print(f"対象: {key}  操作: {operation}")
    existing = {s["Name"] for s in signals.list_service_level_objectives().get("SloSummaries", [])}
    goal = {
        "Interval": {"RollingInterval": {"DurationUnit": "DAY", "Duration": 1}},  # 直近 1 日で見る
        "AttainmentGoal": 99.0,  # 99% を目標にする（= 1% はしくじってよい = エラーバジェット）
        "WarningThreshold": 30.0,  # バジェットの残りが 30% を切ったら「注意」
    }
    burn = [{"LookBackWindowMinutes": 5}, {"LookBackWindowMinutes": 60}]  # バーンレート（バジェットを使う速さ）
    if SLO_AVAILABILITY not in existing:
        # ① 可用性: リクエストのうち、サーバーのエラー（5xx）にならなかった割合が 99% 以上
        signals.create_service_level_objective(
            Name=SLO_AVAILABILITY,
            Description="商品一覧のリクエストの 99% が成功する（直近 1 日）",
            RequestBasedSliConfig={
                "RequestBasedSliMetricConfig": {"KeyAttributes": key, "OperationName": operation, "MetricType": "AVAILABILITY"},
            },
            Goal=goal,
            BurnRateConfigurations=burn,
        )
        print(f"作りました: {SLO_AVAILABILITY}")
    if SLO_LATENCY not in existing:
        # ② 応答時間: 1 分ごとの p95 が 500 ミリ秒未満である「分」の割合が 99% 以上
        signals.create_service_level_objective(
            Name=SLO_LATENCY,
            Description="商品一覧の p95 が 500 ms 未満の時間が 99% 以上（直近 1 日）",
            SliConfig={
                "SliMetricConfig": {
                    "KeyAttributes": key, "OperationName": operation, "MetricType": "LATENCY",
                    "Statistic": "p95", "PeriodSeconds": 60,
                },
                "MetricThreshold": 500,
                "ComparisonOperator": "LessThan",
            },
            Goal=goal,
            BurnRateConfigurations=burn,
        )
        print(f"作りました: {SLO_LATENCY}")
    print("数分たつと、CloudWatch → Application Signals → サービスレベル目標（SLO）に数字が出ます")


def our_slos() -> list[dict]:
    return [s for s in signals.list_service_level_objectives().get("SloSummaries", []) if s["Name"].startswith("chaos-drill-")]


def cmd_show() -> None:
    slos = our_slos()
    if not slos:
        print("まだ SLO がありません（python slo.py create）")
        return
    res = signals.batch_get_service_level_objective_budget_report(
        Timestamp=dt.datetime.now(dt.timezone.utc), SloIds=[s["Arn"] for s in slos])
    for r in res.get("Reports", []):
        print(f"■ {r['Name']}")
        print(f"  状態: {r.get('BudgetStatus')}  達成率: {r.get('Attainment', 0):.3f}%")
        if "TotalBudgetRequests" in r:
            total, left = r["TotalBudgetRequests"], r.get("BudgetRequestsRemaining", 0)
            print(f"  エラーバジェット: 失敗してよいリクエスト {total} 回のうち、残り {left} 回")
        elif "TotalBudgetSeconds" in r:
            total, left = r["TotalBudgetSeconds"], r.get("BudgetSecondsRemaining", 0)
            print(f"  エラーバジェット: 目標を外れてよい時間 {total // 60} 分のうち、残り {left // 60} 分")
    for e in res.get("Errors", []):
        print(f"  （読めませんでした: {e.get('Name')} {e.get('ErrorMessage')}）")


def cmd_delete() -> None:
    slos = our_slos()
    for s in slos:
        signals.delete_service_level_objective(Id=s["Arn"])
        print(f"消しました: {s['Name']}")
    if not slos:
        print("この教材の SLO はありません")


def main() -> None:
    parser = argparse.ArgumentParser(description="Application Signals の SLO を操作する")
    parser.add_argument("cmd", choices=["services", "create", "show", "delete"])
    args = parser.parse_args()
    {"services": cmd_services, "create": cmd_create, "show": cmd_show, "delete": cmd_delete}[args.cmd]()


if __name__ == "__main__":
    main()
