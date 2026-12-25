"""設計の選択肢を、練習用の単価で比べる（gp2 と gp3・Graviton・S3・NAT・停止スケジュール）。

★ 計算するだけ。AWS には接続しない。単価は data/price_sheet.csv の練習用の値。

使い方:
  python compare_cost.py ebs --gb 2400
  python compare_cost.py graviton --count 7
  python compare_cost.py s3 --gb 9000 --read-gb 100
  python compare_cost.py nat --gb 1200 --az 2
  python compare_cost.py schedule --count 5 --hours 12 --days 5
"""
import argparse

from common import HOURS_PER_MONTH, pad, prices

P = prices()


def show(title: str, options: list[tuple[str, float]]) -> None:
    print(title)
    base = options[0][1]
    for name, cost in options:
        diff = "" if cost == base else f"（{cost - base:+,.2f}）"
        print(f"  {pad(name, 48)} {cost:10,.2f} USD/月 {diff}")


def ebs(a) -> None:
    show(f"EBS {a.gb:,.0f} GB（gp3 は基本性能 3,000 IOPS・125 MiB/s のまま）",
         [("gp2", a.gb * P["ebs.gp2"]), ("gp3", a.gb * P["ebs.gp3"])])


def graviton(a) -> None:
    h = a.count * HOURS_PER_MONTH
    show(f"EC2 {a.count} 台を 24 時間（同じ 2 vCPU・8 GiB）",
         [("m7i.large（x86）", h * P["m7i.large"]), ("m7g.large（Graviton・arm64）", h * P["m7g.large"])])


def s3(a) -> None:
    show(f"S3 {a.gb:,.0f} GB を保存し、1 か月に {a.read_gb:,.0f} GB 読む（リクエスト料金などは除く）", [
        ("Standard", a.gb * P["s3.standard"]),
        ("Standard-IA", a.gb * P["s3.standard_ia"] + a.read_gb * P["s3.standard_ia.get"]),
        ("Glacier Instant Retrieval", a.gb * P["s3.glacier_ir"] + a.read_gb * P["s3.glacier_ir.get"]),
    ])


def nat(a) -> None:
    hours = HOURS_PER_MONTH * a.az
    show(f"プライベートサブネットから S3 へ 1 か月 {a.gb:,.0f} GB（{a.az} AZ）", [
        ("NAT ゲートウェイ経由", hours * P["nat.hour"] + a.gb * P["nat.gb"]),
        ("S3 インターフェイスエンドポイント", hours * P["vpce.hour"] + a.gb * P["vpce.gb"]),
        ("S3 ゲートウェイエンドポイント（追加料金なし）", 0.0),
    ])
    print("  ※ ほかの通信のために NAT ゲートウェイを残すなら、減るのはデータ処理の分だけです"
          f"（{a.gb * P['nat.gb']:,.2f} USD/月）")


def schedule(a) -> None:
    on = a.hours * a.days / (24 * 7)
    full = a.count * HOURS_PER_MONTH * P["m7i.large"]
    show(f"m7i.large {a.count} 台：1 日 {a.hours} 時間 × 週 {a.days} 日だけ動かす（動いている割合 {on:.1%}）",
         [("24 時間 365 日", full), ("停止スケジュールあり", full * on)])
    print("  ※ 止めている間も、EBS と Elastic IP の料金は続きます")


def main() -> None:
    p = argparse.ArgumentParser(description="設計の選択肢を練習用の単価で比べる（AWS には接続しない）")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("ebs", help="gp2 と gp3")
    s.add_argument("--gb", type=float, default=2400)
    s.set_defaults(func=ebs)
    s = sub.add_parser("graviton", help="x86 と Graviton")
    s.add_argument("--count", type=int, default=7)
    s.set_defaults(func=graviton)
    s = sub.add_parser("s3", help="S3 のストレージクラス")
    s.add_argument("--gb", type=float, default=9000)
    s.add_argument("--read-gb", type=float, default=100)
    s.set_defaults(func=s3)
    s = sub.add_parser("nat", help="NAT ゲートウェイとエンドポイント")
    s.add_argument("--gb", type=float, default=1200)
    s.add_argument("--az", type=int, default=2)
    s.set_defaults(func=nat)
    s = sub.add_parser("schedule", help="停止スケジュール")
    s.add_argument("--count", type=int, default=5)
    s.add_argument("--hours", type=float, default=12)
    s.add_argument("--days", type=int, default=5)
    s.set_defaults(func=schedule)
    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
