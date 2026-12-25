"""請求データの CSV を集計する（Cost Explorer の「グループ化」と「フィルター」の練習用）。

★ 手元の CSV を読むだけ。AWS には接続しないので、費用はかからない。
  （Cost Explorer の API は 1 リクエストごとに課金されるので、この教材のツールでは呼ばない）

使い方:
  python analyze_cost.py                                    # 月ごと × サービス別
  python analyze_cost.py --by environment                   # 環境（タグ）別
  python analyze_cost.py --by usage_type --service "EC2 - Other"
  python analyze_cost.py --by usage_type --environment dev --month 2026-11
  python analyze_cost.py --daily --service AmazonCloudWatch # 日ごとのグラフ
  python analyze_cost.py --spikes                           # いつもと違う日を探す
"""
import argparse
from collections import defaultdict
from statistics import median

from common import pad, read_csv, width

KEYS = ("service", "usage_type", "environment", "system")
UNTAGGED = "（タグなし）"


def load(args) -> list[dict]:
    rows = read_csv(args.file)
    for r in rows:
        r["cost"] = float(r["cost_usd"])
        for k in ("environment", "system"):
            r[k] = r[k] or UNTAGGED
    for key in KEYS:
        want = getattr(args, key)
        if want:
            want = UNTAGGED if want == "none" else want
            rows = [r for r in rows if r[key] == want]
    if args.month:
        rows = [r for r in rows if r["date"].startswith(args.month)]
    return rows


def monthly(rows: list[dict], by: str, top: int) -> None:
    months = sorted({r["date"][:7] for r in rows})
    table = defaultdict(lambda: defaultdict(float))
    for r in rows:
        table[r[by]][r["date"][:7]] += r["cost"]
    last = months[-1]
    order = sorted(table, key=lambda k: -table[k][last])
    total = {m: sum(v[m] for v in table.values()) for m in months}
    w = max(width(k) for k in [*order, "合計"]) + 2
    print(pad(by, w) + "".join(pad(m, 12, True) for m in months) + pad("割合", 8, True))
    print("-" * (w + 12 * len(months) + 8))
    for k in order[:top]:
        share = table[k][last] / total[last] * 100 if total[last] else 0
        print(pad(k, w) + "".join(f"{table[k][m]:12,.2f}" for m in months) + f"{share:7.1f}%")
    if len(order) > top:
        print(f"… ほか {len(order) - top} 件（--top で増やせます）")
    print("-" * (w + 12 * len(months) + 8))
    print(pad("合計", w) + "".join(f"{total[m]:12,.2f}" for m in months) + "  100.0%")
    print(f"（単位: USD。割合は {last} の値）")


def by_day(rows: list[dict]) -> list[tuple[str, float]]:
    days = defaultdict(float)
    for r in rows:
        days[r["date"]] += r["cost"]
    return sorted(days.items())


def daily(rows: list[dict]) -> None:
    days = by_day(rows)
    peak = max(c for _, c in days) or 1
    for d, c in days:
        print(f"{d} {c:9.2f}  {'#' * round(c / peak * 50)}")


def spikes(rows: list[dict], ratio: float, min_usd: float) -> None:
    """使用タイプごとに、直前 14 日の中央値と比べて大きく増えた日を出す（異常検出の考え方の、とても簡単な版）"""
    groups = defaultdict(list)
    for r in rows:
        groups[r["usage_type"], r["service"]].append(r)
    found = 0
    for (usage, service), items in groups.items():
        days = by_day(items)
        for i in range(14, len(days)):
            base = median(c for _, c in days[i - 14:i])
            d, c = days[i]
            if c >= base * ratio and c - base >= min_usd:
                found += 1
                print(f"★ {d}  {usage}（{service}）  いつも {base:.2f} → {c:.2f} USD（+{c - base:.2f}）")
    print(f"\n{found} 件見つかりました（条件: いつもの {ratio} 倍以上、かつ +{min_usd} USD 以上）")


def main() -> None:
    p = argparse.ArgumentParser(description="請求データの CSV を集計する（AWS には接続しない）")
    p.add_argument("--file", default="hayabusa_cost_daily.csv", help="data/ の中のファイル名")
    p.add_argument("--by", choices=KEYS, default="service", help="何でグループ化するか")
    p.add_argument("--month", help="月で絞る（例: 2026-11）")
    for key in KEYS:
        extra = "。none でタグなし" if key in ("environment", "system") else ""
        p.add_argument("--" + key.replace("_", "-"), dest=key, help=f"{key} で絞る{extra}")
    p.add_argument("--top", type=int, default=15)
    p.add_argument("--daily", action="store_true", help="日ごとの金額を棒グラフで出す")
    p.add_argument("--spikes", action="store_true", help="いつもと違う日を探す")
    p.add_argument("--ratio", type=float, default=2.0)
    p.add_argument("--min-usd", type=float, default=5.0)
    args = p.parse_args()

    rows = load(args)
    if not rows:
        raise SystemExit("条件に合う明細がありません。--service などの値を確かめてください。")
    if args.spikes:
        spikes(rows, args.ratio, args.min_usd)
    elif args.daily:
        daily(rows)
    else:
        monthly(rows, args.by, args.top)


if __name__ == "__main__":
    main()
