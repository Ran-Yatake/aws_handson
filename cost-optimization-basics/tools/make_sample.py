"""（講師向け）架空の「はやぶさ運送」の請求データ data/hayabusa_cost_daily.csv を作り直す。

乱数を使わないので、何度実行しても同じファイルになる。AWS には接続しない。

使い方:
  python make_sample.py
"""
import calendar
import csv
from datetime import date, timedelta

from common import DATA, prices

P = prices()
START, END = date(2026, 9, 1), date(2026, 11, 30)
EC2 = "Amazon Elastic Compute Cloud - Compute"
OTHER = "EC2 - Other"
NAT_SPIKE = {date(2026, 10, 20), date(2026, 10, 21), date(2026, 10, 22)}  # NAT 経由の誤ったコピー
DEBUG_LOG_FROM = date(2026, 11, 9)  # デバッグログを出したままにした日


def rows_of(d: date, n: int, log_stored: float):
    """1 日分の明細。戻り値は (サービス, 使用タイプ, 環境, システム, 使用量, 単位, 単価)"""
    per_day = 1 / calendar.monthrange(d.year, d.month)[1]  # GB 月 → 1 日分
    busy = 0.6 if d.weekday() >= 5 else 1.0 + 0.05 * (d.weekday() % 3)  # 平日は配送が多い
    box = "APN1-BoxUsage:m7i.large"
    yield EC2, box, "prod", "tracking", 4 * 24, "Hrs", P["m7i.large"]
    yield EC2, box, "prod", "warehouse", 2 * 24, "Hrs", P["m7i.large"]
    yield EC2, box, "prod", "portal", 24, "Hrs", P["m7i.large"]
    yield EC2, box, "dev", "tracking", 3 * 24, "Hrs", P["m7i.large"]
    yield EC2, box, "dev", "warehouse", 2 * 24, "Hrs", P["m7i.large"]
    yield EC2, "APN1-BoxUsage:c7i.xlarge", "prod", "tracking", 4 * 4, "Hrs", P["c7i.xlarge"]
    gp2 = "APN1-EBS:VolumeUsage.gp2"
    for env, system, gb in (("prod", "tracking", 800), ("prod", "warehouse", 400), ("prod", "portal", 100),
                            ("dev", "tracking", 300), ("dev", "warehouse", 200), ("", "", 600)):
        yield OTHER, gp2, env, system, gb * per_day, "GB-Mo", P["ebs.gp2"]
    yield OTHER, "APN1-EBS:SnapshotUsage", "", "", (1500 + 8 * n) * per_day, "GB-Mo", P["ebs.snapshot"]
    yield OTHER, "APN1-NatGateway-Hours", "prod", "shared", 48, "Hrs", P["nat.hour"]
    nat_gb = 900 if d in NAT_SPIKE else 40 * busy
    yield OTHER, "APN1-NatGateway-Bytes", "prod", "shared", nat_gb, "GB", P["nat.gb"]
    yield OTHER, "APN1-DataTransfer-Regional-Bytes", "prod", "shared", 120 * busy, "GB", P["transfer.az"]
    yield OTHER, "APN1-DataTransfer-Out-Bytes", "prod", "tracking", 25 * busy, "GB", P["transfer.out"]
    rds = "Amazon Relational Database Service"
    yield rds, "APN1-Multi-AZUsage:db.practice", "prod", "tracking", 24, "Hrs", 2 * P["db.practice"]
    yield rds, "APN1-InstanceUsage:db.practice", "dev", "tracking", 24, "Hrs", P["db.practice"]
    s3 = "Amazon Simple Storage Service"
    yield s3, "APN1-TimedStorage-ByteHrs", "prod", "tracking", (9000 + 30 * n) * per_day, "GB-Mo", P["s3.standard"]
    cw = "AmazonCloudWatch"
    ingest = 14 * busy if d >= DEBUG_LOG_FROM else 3 * busy
    yield cw, "APN1-DataProcessing-Bytes", "prod", "tracking", ingest, "GB", P["logs.ingest"]
    yield cw, "APN1-TimedStorage-ByteHrs", "prod", "tracking", log_stored * per_day, "GB-Mo", P["logs.store"]
    vpc = "Amazon Virtual Private Cloud"
    yield vpc, "APN1-PublicIPv4:InUseAddress", "prod", "shared", 4 * 24, "Hrs", P["ipv4"]
    yield vpc, "APN1-PublicIPv4:IdleAddress", "", "", 3 * 24, "Hrs", P["ipv4"]
    yield "Amazon Elastic Load Balancing", "APN1-LoadBalancerUsage", "prod", "tracking", 24, "Hrs", P["alb.hour"]


def main() -> None:
    out = DATA / "hayabusa_cost_daily.csv"
    log_stored = 300.0  # 保持期間を決めていないので、たまり続ける
    with open(out, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["date", "service", "usage_type", "environment", "system", "usage_amount", "unit", "cost_usd"])
        d, n = START, 0
        while d <= END:
            for service, usage, env, system, qty, unit, price in rows_of(d, n, log_stored):
                w.writerow([d.isoformat(), service, usage, env, system, f"{qty:.4f}", unit, f"{qty * price:.4f}"])
                if usage == "APN1-DataProcessing-Bytes":
                    log_stored += qty
            d, n = d + timedelta(days=1), n + 1
    print(f"{out.name} を作りました（{n} 日分）")


if __name__ == "__main__":
    main()
