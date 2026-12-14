"""自分の PC を、Anywhere フリートの「コンピュート」として登録する（04 章）

  python register_compute.py                    登録する（接続先 IP は 127.0.0.1 = この PC だけで遊ぶ）
  python register_compute.py --ip 192.168.1.23  同じネットワークのほかの PC からも接続できるように、PC の IP で登録する
  python register_compute.py --list             フリートに登録されているコンピュートを見る
  python register_compute.py --deregister       登録を解除する（08 章で必ず実行）

登録した情報は tools/.compute.json に保存し、run_servers.py が読み込みます。
"""

import argparse
import json
import re
import socket
from pathlib import Path

import boto3

from stack_outputs import REGION, get_outputs

COMPUTE_FILE = Path(__file__).parent / ".compute.json"
gamelift = boto3.client("gamelift", region_name=REGION)


def default_compute_name():
    # コンピュート名に使えるのは英数字とハイフンだけ
    host = re.sub(r"[^a-zA-Z0-9-]", "-", socket.gethostname()).strip("-").lower()[:40] or "my-pc"
    return f"pc-{host}"


def register(ip, name):
    out = get_outputs()
    res = gamelift.register_compute(
        FleetId=out["FleetId"],
        ComputeName=name,
        IpAddress=ip,  # プレイヤー（クライアント）が接続してくる先
        Location=out["CustomLocationName"],
    )["Compute"]
    info = {
        "fleetId": out["FleetId"],
        "computeName": res["ComputeName"],
        "ipAddress": res["IpAddress"],
        "location": res["Location"],
        "sdkEndpoint": res["GameLiftServiceSdkEndpoint"],  # ゲームサーバーが InitSDK で使う WebSocket の URL
    }
    COMPUTE_FILE.write_text(json.dumps(info, indent=2), encoding="utf-8")
    print(json.dumps(info, indent=2))
    print(f"→ {COMPUTE_FILE.name} に保存しました")


def list_computes():
    res = gamelift.list_compute(FleetId=get_outputs()["FleetId"])
    for c in res.get("ComputeList", []):
        print(f"{c['ComputeName']:30s} {c.get('IpAddress', ''):16s} {c.get('ComputeStatus', '')}  {c.get('Location', '')}")
    if not res.get("ComputeList"):
        print("（登録されているコンピュートはありません）")


def deregister():
    if COMPUTE_FILE.exists():
        info = json.loads(COMPUTE_FILE.read_text(encoding="utf-8"))
        fleet_id, name = info["fleetId"], info["computeName"]
    else:
        fleet_id, name = get_outputs()["FleetId"], default_compute_name()
    gamelift.deregister_compute(FleetId=fleet_id, ComputeName=name)
    print(f"登録を解除しました: {name}")


def main():
    parser = argparse.ArgumentParser(description="Anywhere フリートへのコンピュートの登録・解除")
    parser.add_argument("--ip", default="127.0.0.1", help="プレイヤーが接続してくる IP アドレス")
    parser.add_argument("--name", default=default_compute_name(), help="コンピュート名（英数字とハイフン）")
    parser.add_argument("--list", action="store_true", help="登録済みのコンピュートを表示する")
    parser.add_argument("--deregister", action="store_true", help="登録を解除する")
    args = parser.parse_args()
    if args.list:
        list_computes()
    elif args.deregister:
        deregister()
    else:
        register(args.ip, args.name)


if __name__ == "__main__":
    main()
