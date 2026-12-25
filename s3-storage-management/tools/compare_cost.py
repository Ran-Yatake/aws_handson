"""ストレージクラスごとの費用をざっくり比べる。AWS には接続しない。

★ 単価は 2026 年 12 月に確認した東京リージョンの値（USD）。変わることがあるので、
  正確な金額は https://aws.amazon.com/s3/pricing/ で確認すること。

使い方:
  python compare_cost.py --size-mb 5 --count 10000 --days 365
  python compare_cost.py --size-mb 5 --count 10000 --days 365 --retrieve-percent 200
  python compare_cost.py --size-mb 0.02 --count 100000 --days 30
"""
import argparse

GB = 1024 ** 3
KB = 1024
MONTH = 30.0

# 保存 USD/GB・月, 直接 PUT する料金 USD/1,000 回, 取り出し USD/GB（標準の取り出し）, 最低保存日数, 最小の課金サイズ
CLASSES = [
    ("STANDARD", 0.025, 0.0047, 0.0, 0, 0),
    ("STANDARD_IA", 0.0138, 0.01, 0.01, 30, 128 * KB),
    ("ONEZONE_IA", 0.011, 0.01, 0.01, 30, 128 * KB),
    ("GLACIER_IR", 0.005, 0.02, 0.03, 90, 128 * KB),
    ("GLACIER", 0.0045, 0.03426, 0.011, 90, 0),        # S3 Glacier Flexible Retrieval
    ("DEEP_ARCHIVE", 0.002, 0.065, 0.022, 180, 0),
]
STANDARD_PRICE = 0.025


def cost(cls, size, count, days, percent):
    """1 つのクラスの (保存, リクエスト, 取り出し) の費用を返す"""
    name, storage, put, retrieval, min_days, min_size = cls
    months = max(days, min_days) / MONTH                       # 早く消しても最低保存期間の分はかかる
    keep = max(size, min_size) / GB * storage                  # 小さくても最小サイズの分はかかる
    if name in ("GLACIER", "DEEP_ARCHIVE"):                    # 1 個ごとに 40 KB の管理データが付く
        keep += 32 * KB / GB * storage + 8 * KB / GB * STANDARD_PRICE
    return keep * count * months, put * count / 1000, size * count / GB * percent / 100 * retrieval


def main():
    p = argparse.ArgumentParser(description="ストレージクラスごとの費用の目安を比べる")
    p.add_argument("--size-mb", type=float, default=5, help="1 個の大きさ（MB）")
    p.add_argument("--count", type=int, default=10000, help="個数")
    p.add_argument("--days", type=int, default=365, help="保存する日数")
    p.add_argument("--retrieve-percent", type=float, default=0, help="期間中に取り出す量（全体に対する %%。2 回ずつなら 200）")
    p.add_argument("--yen", type=float, default=150, help="1 ドルの円")
    args = p.parse_args()
    if args.size_mb <= 0 or args.count < 1 or args.days < 1 or args.retrieve_percent < 0:
        p.error("大きさ・個数・日数は正の数、取り出す量は 0 以上で指定してください")

    size = args.size_mb * 1024 * 1024
    print(f"{args.size_mb} MB × {args.count:,} 個（{size * args.count / GB:,.1f} GB）を {args.days} 日保存し、"
          f"{args.retrieve_percent:g}% を取り出す場合\n")
    print(f"{'クラス':<16}{'保存':>9}{'書き込み':>9}{'取り出し':>8}{'合計 USD':>10}{'円':>10}")
    best = None
    for cls in CLASSES:
        parts = cost(cls, size, args.count, args.days, args.retrieve_percent)
        total = sum(parts)
        note = "  ※最低保存期間の分まで課金" if args.days < cls[4] else ""
        print(f"{cls[0]:<18}{parts[0]:>11.3f}{parts[1]:>13.3f}{parts[2]:>12.3f}{total:>12.3f}{total * args.yen:>12,.0f}{note}")
        if best is None or total < best[1]:
            best = (cls[0], total)
    print(f"\n費用だけなら、いちばん安いのは {best[0]}。")
    print("ただし、取り出しにかかる時間（GLACIER は分〜時間、DEEP_ARCHIVE は 12 時間以内〜）と、")
    print("AZ の数（ONEZONE_IA は 1 つ）も合わせて選ぶこと。データ転送・GET・INTELLIGENT_TIERING は計算に入れていない。")


if __name__ == "__main__":
    main()
