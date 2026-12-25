"""Savings Plans の「コミットメント」をいくらにすると得かを、練習用の単価で計算する。

★ 計算するだけ。AWS には接続せず、何も購入しない。割引率は練習用の値で、実際の料金ではない。

使い方:
  python plan_compare.py                  # 停止スケジュールを入れる前（12 台がずっと動く）
  python plan_compare.py --profile after  # 停止スケジュールを入れた後（夜間・休日は 7 台）
  python plan_compare.py --profile after --discount 0.45
  python plan_compare.py --breakeven      # 予約は何 % 使えば元が取れるか
"""
import argparse

from common import HOURS_PER_MONTH, prices, read_csv


def main() -> None:
    p = argparse.ArgumentParser(description="Savings Plans のコミットメントの計算練習（購入はしない）")
    p.add_argument("--profile", choices=("before", "after"), default="before", help="停止スケジュールの前／後")
    p.add_argument("--discount", type=float, help="割引率（既定は単価表の EC2 Instance Savings Plans 1 年）")
    p.add_argument("--breakeven", action="store_true", help="割引率ごとの損益分岐点を表示する")
    args = p.parse_args()
    price = prices()
    d = price["discount.ec2_sp_1y"] if args.discount is None else args.discount
    if not 0 < d < 1:
        p.error("--discount は 0 より大きく 1 より小さい数で指定してください（30% なら 0.30）")

    if args.breakeven:
        print("割引率 → 1 か月のうち、これ以上動かすなら予約が得")
        for rate in (0.25, 0.30, 0.45):
            use = 1 - rate
            print(f"  {rate:.0%} 引き → {use:.0%}（1 日平均 {24 * use:.1f} 時間）")
        return

    # 時間帯ごとの台数と、1 か月の中でのその時間の数（平日 5/7・休日 2/7）
    slots = []
    for r in read_csv("hayabusa_ec2_profile.csv"):
        for day, share in (("weekday", 5 / 7), ("weekend", 2 / 7)):
            slots.append((int(r[f"{day}_{args.profile}"]), HOURS_PER_MONTH / 24 * share))

    od = price["m7i.large"]
    used = sum(n * h for n, h in slots)
    base = used * od
    print(f"プロファイル: {args.profile}   オンデマンドだけなら 1 か月 {base:,.2f} USD\n")
    print("コミット   コミットメント   1 か月の合計   オンデマンド比   使用率   カバー率")
    best = (base, 0)
    for n in (0, 3, 5, 7, 9, 12):
        commit = n * od * (1 - d)  # 1 時間あたりのコミットメント（割引後の単価で数える）
        covered = sum(min(k, n) * h for k, h in slots)
        # コミットメントは使わなくても毎時間払う。はみ出した分はオンデマンド
        cost = commit * HOURS_PER_MONTH + (used - covered) * od
        util = covered / (n * HOURS_PER_MONTH) if n else 0
        best = min(best, (cost, n))
        print(f"{n:4d} 台分  {commit:7.3f} USD/時  {cost:10,.2f} USD  {cost / base - 1:+12.1%}"
              f"  {util:7.1%}  {covered / used:8.1%}")
    print(f"\nこの中で一番安いのは {best[1]} 台分のコミットメント（練習用の割引率 {d:.0%}）")


if __name__ == "__main__":
    main()
