"""register_device.py で作った証明書を、ポリシー・モノから外して削除する。

`npx cdk destroy` の前に必ず実行すること。
証明書がつながったままだと、モノやポリシーを削除できず cdk destroy が失敗する。
"""

import argparse
import json
import pathlib
import shutil
import sys

import boto3

BASE_DIR = pathlib.Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description="IoT デバイスの証明書を削除します")
    parser.add_argument("--thing", default="factory-twin-gateway", help="モノの名前（既定: factory-twin-gateway）")
    args = parser.parse_args()

    config_path = BASE_DIR / f"config.{args.thing}.json"
    if not config_path.exists():
        sys.exit(f"{config_path.name} が見つかりません。登録済みのデバイスはありません。")
    config = json.loads(config_path.read_text())

    iot = boto3.client("iot", region_name=config["region"])
    cert_arn = config["certificateArn"]

    print("1/4 モノから証明書を外しています...")
    iot.detach_thing_principal(thingName=config["thingName"], principal=cert_arn)

    print("2/4 ポリシーを証明書から外しています...")
    iot.detach_policy(policyName=config["policyName"], target=cert_arn)

    print("3/4 証明書を無効化して削除しています...")
    iot.update_certificate(certificateId=config["certificateId"], newStatus="INACTIVE")
    iot.delete_certificate(certificateId=config["certificateId"])

    print("4/4 ローカルの証明書ファイルを削除しています...")
    shutil.rmtree(BASE_DIR / "certs" / args.thing, ignore_errors=True)
    config_path.unlink()

    print("削除が完了しました。次は infra フォルダで `npx cdk destroy` を実行してください。")


if __name__ == "__main__":
    main()
