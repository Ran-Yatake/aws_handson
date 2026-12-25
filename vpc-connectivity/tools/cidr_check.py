"""CIDR の重なりを調べる（AWS には接続しない。標準ライブラリだけで動く）。

使い方:
  python cidr_check.py                                    # あかつき物産のアドレス計画を調べる
  python cidr_check.py 本社=10.10.0.0/16 新店=10.10.128.0/20
"""
import argparse
import ipaddress
from itertools import combinations

PLAN = ["本社=10.10.0.0/16", "店舗1号店=10.20.0.0/16", "店舗2号店=10.21.0.0/16",
        "共有サービス=10.30.0.0/16", "お試し=10.30.0.0/16"]


def parse(item: str) -> tuple[str, ipaddress.IPv4Network]:
    name, sep, cidr = item.partition("=")
    if not sep:
        name, cidr = item, item
    try:
        return name, ipaddress.IPv4Network(cidr)
    except ValueError as e:
        raise SystemExit(f"CIDR の書き方を確かめてください: {item}（{e}）")


def overlaps(nets: list[tuple[str, ipaddress.IPv4Network]]) -> list[tuple[str, str]]:
    return [(a, b) for (a, na), (b, nb) in combinations(nets, 2) if na.overlaps(nb)]


def main() -> None:
    p = argparse.ArgumentParser(description="CIDR の重なりを調べる")
    p.add_argument("items", nargs="*", help="名前=CIDR（省略すると、教材のアドレス計画）")
    nets = [parse(i) for i in (p.parse_args().items or PLAN)]
    print("■ アドレス計画")
    for name, net in nets:
        print(f"  {net!s:18} {net[0]} 〜 {net[-1]}  {name}")
    print("\n■ 重なり")
    found = overlaps(nets)
    for a, b in found:
        print(f"  NG  {a} と {b} は重なっています（このままでは、ピアリングで直接つなげません）")
    if not found:
        print("  OK  重なりはありません")


if __name__ == "__main__":
    main()
