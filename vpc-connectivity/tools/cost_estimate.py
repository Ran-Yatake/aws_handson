"""つなぎ方ごとの費用の概算を出す（AWS には接続しない）。

単価は 2026 年 12 月に AWS の公開料金表（東京リージョン）などで調べた目安。変わることがあるので、
正確な金額は公式の料金ページで確認する。データ処理・データ転送の料金は含まない。

使い方:
  python cost_estimate.py              # 1 時間・1 日・30 日の概算
  python cost_estimate.py --yen 160    # 為替を変える
"""
import argparse

# 1 時間あたりの単価（USD・東京リージョン・執筆時点の目安）
EC2 = 0.0136             # t3.micro（Linux）
PUBLIC_IP = 0.005        # パブリック IPv4 アドレス
EBS = 8 * 0.096 / 730    # gp3 8 GiB
TGW_ATTACHMENT = 0.07    # Transit Gateway の VPC アタッチメント
ENDPOINT = 0.014         # インターフェイスエンドポイント（1 AZ）
NLB = 0.0243             # Network Load Balancer（NLCU は別）
SERVER = EC2 + PUBLIC_IP + EBS

PLANS = {
    "EC2 3 台だけ（ピアリング）": 3 * SERVER,
    "EC2 4 台 + TGW アタッチメント 4 つ": 4 * SERVER + 4 * TGW_ATTACHMENT,
    "EC2 3 台 + NLB + エンドポイント 1 つ": 3 * SERVER + NLB + ENDPOINT,
    "（中断中）EC2 3 台を停止・EBS だけ": 3 * EBS,
}


def main() -> None:
    p = argparse.ArgumentParser(description="つなぎ方ごとの費用の概算")
    p.add_argument("--yen", type=float, default=150, help="1 ドルの円（既定: 150）")
    yen = p.parse_args().yen
    print(f"東京リージョン・執筆時点の目安・1 ドル = {yen:g} 円・税別・データ量の料金は別\n")
    print(f"{'1 時間':>9} {'1 日':>10} {'30 日':>11}  構成")
    for name, usd in PLANS.items():
        print(f"{usd * yen:9.1f}円 {usd * yen * 24:9.0f}円 {usd * yen * 720:10,.0f}円  {name}")


if __name__ == "__main__":
    main()
