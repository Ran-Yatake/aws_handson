"""RCU / WCU の計算の答え合わせ（AWS にはつながない）。

使い方:
  python capacity_calc.py read  --size-kb 6 --per-sec 100                  # 結果整合性（既定）
  python capacity_calc.py read  --size-kb 6 --per-sec 100 --mode strong
  python capacity_calc.py write --size-kb 2.5 --per-sec 40
  python capacity_calc.py write --size-kb 0.5 --per-sec 10 --mode transaction
"""
import argparse
import math

READ = {"eventual": (0.5, "結果整合性"), "strong": (1, "強い整合性"), "transaction": (2, "トランザクション")}
WRITE = {"standard": (1, "標準"), "transaction": (2, "トランザクション")}


def units(size_kb: float, per_sec: float, block_kb: int, factor: float) -> tuple[int, float, int]:
    """(1 件のブロック数, 1 件のユニット, 1 秒に必要なユニット)"""
    blocks = max(1, math.ceil(size_kb / block_kb))  # 先に 1 件ごとに切り上げる
    return blocks, blocks * factor, math.ceil(blocks * factor * per_sec)


def main() -> None:
    p = argparse.ArgumentParser(description="RCU / WCU を計算する")
    p.add_argument("kind", choices=["read", "write"])
    p.add_argument("--size-kb", type=float, required=True, help="項目 1 件の大きさ（KB）")
    p.add_argument("--per-sec", type=float, required=True, help="1 秒あたりの件数")
    p.add_argument("--mode", default=None, help="read: eventual/strong/transaction　write: standard/transaction")
    args = p.parse_args()
    table, block, unit, default = ((READ, 4, "RCU", "eventual") if args.kind == "read"
                                   else (WRITE, 1, "WCU", "standard"))
    mode = args.mode or default
    if mode not in table:
        p.error(f"--mode は {' / '.join(table)} のどれかにしてください")
    if args.size_kb <= 0 or args.per_sec <= 0:
        p.error("大きさと件数は、0 より大きくしてください")
    factor, name = table[mode]
    blocks, one, need = units(args.size_kb, args.per_sec, block, factor)
    print(f"① {args.size_kb:g} KB ÷ {block} KB を切り上げ → {blocks}")
    print(f"② {name}なので × {factor:g} → 1 件あたり {one:g} {unit}")
    print(f"③ 1 秒に {args.per_sec:g} 件 → {need} {unit}")


if __name__ == "__main__":
    main()
