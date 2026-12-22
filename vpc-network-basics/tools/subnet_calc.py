"""CIDR とサブネットの計算を確かめるスクリプト（標準ライブラリだけで動く。AWS には接続しない）

使い方:
  python subnet_calc.py                     # この教材の設計（10.0.0.0/16 と 4 つの /24）を表示
  python subnet_calc.py 10.0.0.0/16 24      # 10.0.0.0/16 を /24 に分けたときの先頭の数個を表示
  python subnet_calc.py 192.168.10.0/28     # 1 つの CIDR を詳しく表示（AWS が予約する 5 つの IP つき）
"""
import ipaddress
import sys

# この教材の設計（03 章）
DESIGN = [
    ("midorino-public-a", "10.0.0.0/24", "ap-northeast-1a", "パブリック"),
    ("midorino-public-c", "10.0.1.0/24", "ap-northeast-1c", "パブリック"),
    ("midorino-private-a", "10.0.2.0/24", "ap-northeast-1a", "プライベート"),
    ("midorino-private-c", "10.0.3.0/24", "ap-northeast-1c", "プライベート"),
]
VPC_CIDR = "10.0.0.0/16"


def reserved_ips(net: ipaddress.IPv4Network) -> list[tuple[str, str]]:
    """AWS がサブネットごとに予約する 5 つの IP アドレス"""
    base = net.network_address
    return [
        (str(base), "ネットワークアドレス"),
        (str(base + 1), "VPC ルーター用"),
        (str(base + 2), "DNS 用（Amazon 提供の DNS）"),
        (str(base + 3), "将来の利用のため予約"),
        (str(net.broadcast_address), "ブロードキャストアドレス（VPC では使わないが予約）"),
    ]


def describe(cidr: str) -> None:
    net = ipaddress.ip_network(cidr, strict=True)
    total = net.num_addresses
    print(f"CIDR            : {net}")
    print(f"サブネットマスク: {net.netmask}")
    print(f"範囲            : {net.network_address} 〜 {net.broadcast_address}")
    print(f"IP の総数       : {total:,} 個（2 の {32 - net.prefixlen} 乗）")
    if net.prefixlen < 16 or net.prefixlen > 28:
        print("※ AWS の VPC・サブネットに使えるのは /16 〜 /28 です")
    usable = total - 5
    print(f"使える IP       : {usable:,} 個（AWS が 5 つ予約するため）")
    print("予約される 5 つ :")
    for ip, why in reserved_ips(net):
        print(f"  {ip:<15} {why}")


def split(cidr: str, new_prefix: int, show: int = 6) -> None:
    net = ipaddress.ip_network(cidr, strict=True)
    subnets = list(net.subnets(new_prefix=new_prefix))
    print(f"{net} を /{new_prefix} に分けると {len(subnets):,} 個のサブネットになります（1 つあたり使える IP は {subnets[0].num_addresses - 5:,} 個）")
    for s in subnets[:show]:
        print(f"  {s}")
    if len(subnets) > show:
        print(f"  …（あと {len(subnets) - show:,} 個）")


def show_design() -> None:
    vpc = ipaddress.ip_network(VPC_CIDR)
    print(f"VPC: {vpc}（IP の総数 {vpc.num_addresses:,} 個）\n")
    print(f"{'名前':<20}{'CIDR':<15}{'AZ':<17}{'種類':<8}{'使える IP':>8}")
    nets = []
    for name, cidr, az, kind in DESIGN:
        net = ipaddress.ip_network(cidr)
        nets.append(net)
        ok = "OK" if net.subnet_of(vpc) else "VPC の外！"
        print(f"{name:<20}{cidr:<15}{az:<17}{kind:<8}{net.num_addresses - 5:>8}  {ok}")
    # 重なりのチェック
    for i, a in enumerate(nets):
        for b in nets[i + 1:]:
            if a.overlaps(b):
                print(f"※ {a} と {b} が重なっています")
    print("\n例：midorino-public-a で予約される 5 つ")
    for ip, why in reserved_ips(nets[0]):
        print(f"  {ip:<15} {why}")


def main() -> None:
    args = sys.argv[1:]
    try:
        if not args:
            show_design()
        elif len(args) == 1:
            describe(args[0])
        else:
            split(args[0], int(args[1]))
    except ValueError as e:
        print(f"CIDR の書き方が正しくありません: {e}")
        print("例: 10.0.0.0/16（ホスト部が 0 で終わる形で書きます）")
        sys.exit(1)


if __name__ == "__main__":
    main()
