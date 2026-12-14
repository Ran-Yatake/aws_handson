"""デバイス（モノ）用の証明書を作成し、ポリシーとモノに紐づけて config.json を作る。

使い方:
    python register_device.py                 # 既定: モノ delivery-01 / ポリシー LocationTrackerDevicePolicy
    python register_device.py --thing delivery-02 # 別のモノを登録する場合（先に CDK 側でモノを作ること）

作られるファイル（device/certs/ 以下。Git には絶対に入れないこと）:
    certificate.pem.crt  … デバイス証明書（身分証）
    private.pem.key      … 秘密鍵（印鑑）
    AmazonRootCA1.pem    … ルート CA 証明書（AWS 側が本物か確かめるため）
"""

import argparse
import json
import pathlib
import sys
import urllib.request

import boto3

ROOT_CA_URL = "https://www.amazontrust.com/repository/AmazonRootCA1.pem"
BASE_DIR = pathlib.Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description="IoT デバイスの証明書を作成して登録します")
    parser.add_argument("--thing", default="delivery-01", help="モノの名前（既定: delivery-01）")
    parser.add_argument("--policy", default="LocationTrackerDevicePolicy", help="IoT ポリシー名")
    parser.add_argument("--region", default=None, help="リージョン（省略時は AWS CLI の設定を使う）")
    args = parser.parse_args()

    certs_dir = BASE_DIR / "certs" / args.thing
    config_path = BASE_DIR / f"config.{args.thing}.json"
    if config_path.exists():
        sys.exit(f"{config_path.name} が既にあります。作り直す場合は先に unregister_device.py を実行してください。")

    session = boto3.session.Session(region_name=args.region)
    iot = session.client("iot")
    print(f"リージョン: {session.region_name}")

    # 1. モノとポリシーが CDK で作られているか確認
    iot.describe_thing(thingName=args.thing)
    iot.get_policy(policyName=args.policy)

    # 2. 証明書と秘密鍵を作成（秘密鍵はこの API の応答でしか取得できない！）
    print("1/4 証明書と秘密鍵を作成しています...")
    cert = iot.create_keys_and_certificate(setAsActive=True)
    certs_dir.mkdir(parents=True, exist_ok=True)
    (certs_dir / "certificate.pem.crt").write_text(cert["certificatePem"])
    (certs_dir / "private.pem.key").write_text(cert["keyPair"]["PrivateKey"])

    # 3. 証明書にポリシー（何をしてよいか）とモノ（誰なのか）を紐づける
    print("2/4 ポリシーとモノを証明書に紐づけています...")
    iot.attach_policy(policyName=args.policy, target=cert["certificateArn"])
    iot.attach_thing_principal(thingName=args.thing, principal=cert["certificateArn"])

    # 4. ルート CA 証明書をダウンロード
    print("3/4 ルート CA 証明書をダウンロードしています...")
    with urllib.request.urlopen(ROOT_CA_URL, timeout=30) as res:
        (certs_dir / "AmazonRootCA1.pem").write_bytes(res.read())

    # 5. 接続先（アカウントごとに異なる IoT のエンドポイント）を取得
    print("4/4 接続先エンドポイントを取得しています...")
    endpoint = iot.describe_endpoint(endpointType="iot:Data-ATS")["endpointAddress"]

    config = {
        "region": session.region_name,
        "endpoint": endpoint,
        "thingName": args.thing,
        "policyName": args.policy,
        "certificateArn": cert["certificateArn"],
        "certificateId": cert["certificateId"],
        "certFile": str((certs_dir / "certificate.pem.crt").relative_to(BASE_DIR)),
        "keyFile": str((certs_dir / "private.pem.key").relative_to(BASE_DIR)),
        "caFile": str((certs_dir / "AmazonRootCA1.pem").relative_to(BASE_DIR)),
    }
    config_path.write_text(json.dumps(config, indent=2, ensure_ascii=False))

    print()
    print("登録が完了しました！")
    print(f"  エンドポイント : {endpoint}")
    print(f"  証明書 ID      : {cert['certificateId'][:12]}...")
    print(f"  設定ファイル   : device/{config_path.name}")
    print(f"次は: python simulator.py --thing {args.thing}")


if __name__ == "__main__":
    main()
