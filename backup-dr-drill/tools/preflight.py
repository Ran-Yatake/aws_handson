"""デプロイの前の確認（読むだけ。何も変更しません）。

    python preflight.py

調べること:
  - どのアカウントで動かしているか（下 4 桁だけ表示）
  - 大阪リージョン（ap-northeast-3）を使えるか
  - AWS Backup の「DynamoDB の高度な機能」が東京・大阪で有効か（大阪へのコピーに必要）
  - CDK のブートストラップが東京・大阪で済んでいるか
  - 教材のスタックがすでにあるか
"""
import boto3
from botocore.exceptions import ClientError, NoCredentialsError

from common import DR_REGION, PRIMARY_REGION, STACKS, mask_account

OK, WARN, NG = "OK  ", "注意", "NG  "


def line(mark: str, text: str) -> None:
    print(f"  {mark}  {text}")


def main() -> None:
    try:
        ident = boto3.client("sts", region_name=PRIMARY_REGION).get_caller_identity()
    except NoCredentialsError:
        raise SystemExit("AWS の認証情報が見つかりません。02 章の手順で設定してください。")
    print(f"■ アカウント: {mask_account(ident['Account'])}（下 4 桁）")
    print(f"  リージョン: 東京 {PRIMARY_REGION} / 大阪 {DR_REGION}")
    problems = 0

    print("■ 大阪リージョン")
    try:
        regions = boto3.client("ec2", region_name=PRIMARY_REGION).describe_regions(
            AllRegions=True, RegionNames=[DR_REGION])["Regions"]
        status = regions[0].get("OptInStatus", "")
        if status in ("opt-in-not-required", "opted-in"):
            line(OK, f"{DR_REGION} を使えます（{status}）")
        else:
            line(NG, f"{DR_REGION} が有効ではありません（{status}）。講師に相談してください")
            problems += 1
    except ClientError as e:
        line(WARN, f"確かめられませんでした（{e.response['Error']['Code']}）")

    print("■ AWS Backup の DynamoDB の設定")
    for region in (PRIMARY_REGION, DR_REGION):
        try:
            rs = boto3.client("backup", region_name=region).describe_region_settings()
        except ClientError as e:
            line(WARN, f"{region}: 確かめられませんでした（{e.response['Error']['Code']}）")
            continue
        opt_in = rs.get("ResourceTypeOptInPreference", {}).get("DynamoDB")
        managed = rs.get("ResourceTypeManagementPreference", {}).get("DynamoDB")
        if opt_in and managed:
            line(OK, f"{region}: DynamoDB を対象にする=有効、高度な機能=有効")
        else:
            problems += 1
            line(NG, f"{region}: DynamoDB を対象にする={opt_in}、高度な機能={managed}")
            print(f"        → 大阪へのコピーには両方が必要です。02 章の手順で有効にしてください：")
            print(f"          aws backup update-region-settings --region {region} \\")
            print(f"            --resource-type-opt-in-preference DynamoDB=true \\")
            print(f"            --resource-type-management-preference DynamoDB=true")

    print("■ CDK のブートストラップ")
    for region in (PRIMARY_REGION, DR_REGION):
        try:
            boto3.client("cloudformation", region_name=region).describe_stacks(StackName="CDKToolkit")
            line(OK, f"{region}: 済み")
        except ClientError:
            line(WARN, f"{region}: まだです → 02 章の「npx cdk bootstrap」を実行してください")

    print("■ 教材のスタック")
    for which, (name, region) in STACKS.items():
        try:
            st = boto3.client("cloudformation", region_name=region).describe_stacks(StackName=name)["Stacks"][0]
            line(WARN, f"{name}（{region}）: すでにあります（{st['StackStatus']}）")
        except ClientError:
            line(OK, f"{name}（{region}）: まだありません")

    print()
    if problems:
        print(f"NG が {problems} 件あります。上の案内に従って直してから、もう一度実行してください。")
    else:
        print("準備 OK です。03 章に進みましょう。")


if __name__ == "__main__":
    main()
