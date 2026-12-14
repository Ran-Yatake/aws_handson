"""デプロイの前の確認：GuardDuty・Config・Security Hub が「すでに有効か」を調べ、CDK の設定の推奨値を表示する。

    python preflight.py

すでに有効なサービスを CDK で重ねて有効にしようとすると、デプロイが失敗したり、
組織（AWS Organizations）の設定とぶつかったりする。必ずデプロイの前に実行する（02 章）。
このスクリプトは「読むだけ」で、何も変更しない。
"""
import json

import boto3
from botocore.exceptions import ClientError, NoCredentialsError

from stack_outputs import REGION, STACK_NAME

NEEDED_TYPES = {"AWS::EC2::SecurityGroup", "AWS::S3::Bucket", "AWS::IAM::User"}


def code(e: ClientError) -> str:
    return e.response["Error"]["Code"]


def mark(ok: bool) -> str:
    return "OK  " if ok else "注意"


def our_stack_outputs() -> dict:
    """教材のスタックがすでにあれば、その出力を返す（「このスタックが有効にしたもの」を見分けるため）。"""
    cfn = boto3.client("cloudformation", region_name=REGION)
    try:
        stack = cfn.describe_stacks(StackName=STACK_NAME)["Stacks"][0]
        return {o["OutputKey"]: o["OutputValue"] for o in stack.get("Outputs", [])}
    except ClientError:
        return {}


def check_identity() -> None:
    ident = boto3.client("sts", region_name=REGION).get_caller_identity()
    acct = ident["Account"]
    print(f"■ アカウント: ********{acct[-4:]}（下 4 桁）  ARN の種類: {ident['Arn'].split(':')[5].split('/')[0]}")
    print(f"  リージョン: {REGION}")


def check_organizations() -> bool:
    """Organizations の配下なら True。"""
    org = boto3.client("organizations", region_name=REGION)
    print("■ AWS Organizations")
    try:
        info = org.describe_organization()["Organization"]
        print("  注意  このアカウントは Organizations の組織に入っています。")
        print("        組織でセキュリティサービスを一括管理している（委任管理者がいる）場合、")
        print("        この教材のデプロイが組織の設定とぶつかります。講師に相談してください。")
        print(f"        （組織の機能セット: {info.get('FeatureSet', '?')}）")
        return True
    except ClientError as e:
        if code(e) == "AWSOrganizationsNotInUseException":
            print("  OK    組織には入っていません（自分専用のアカウント）")
            return False
        print(f"  注意  確認できませんでした（{code(e)}）。組織の配下で権限が絞られている可能性があります。")
        return True


def check_guardduty(managed_by_stack: bool) -> bool:
    """推奨値（enableGuardDuty）を返す。"""
    gd = boto3.client("guardduty", region_name=REGION)
    print("■ Amazon GuardDuty")
    ids = gd.list_detectors().get("DetectorIds", [])
    if not ids:
        print("  OK    まだ有効ではありません → この教材で有効にします（30 日間の無料トライアルの対象になることがあります）")
        return True
    det = gd.get_detector(DetectorId=ids[0])
    print(f"  {mark(managed_by_stack)}  すでにディテクターがあります（状態: {det.get('Status')}）")
    try:
        admin = gd.get_administrator_account(DetectorId=ids[0]).get("Administrator")
        if admin:
            print("  注意  組織の管理者アカウントに管理されています。設定を変えないでください。")
    except ClientError:
        pass
    if managed_by_stack:
        print("        ↑ これは教材のスタックが作ったものです → true のままにします")
        return True
    print("        → CDK では有効にしません（enableGuardDuty=false）。今のディテクターをそのまま使います")
    return False


def check_config(managed_by_stack: bool) -> bool:
    """推奨値（enableConfigRecorder）を返す。"""
    cfg = boto3.client("config", region_name=REGION)
    print("■ AWS Config")
    recs = cfg.describe_configuration_recorders().get("ConfigurationRecorders", [])
    if not recs:
        print("  OK    レコーダーはまだありません → この教材で作ります（記録するのは 3 種類のリソースだけ）")
        return True
    rec = recs[0]
    status = cfg.describe_configuration_recorder_status().get("ConfigurationRecordersStatus", [{}])
    recording = status[0].get("recording") if status else None
    print(f"  {mark(managed_by_stack)}  すでにレコーダーがあります（名前: {rec.get('name')}・記録中: {recording}）")
    if managed_by_stack:
        print("        ↑ これは教材のスタックが作ったものです → true のままにします")
        return True
    group = rec.get("recordingGroup", {})
    if group.get("allSupported"):
        print("        すべてのリソースを記録しています → 教材のルールはそのまま評価されます")
    else:
        missing = NEEDED_TYPES - set(group.get("resourceTypes", []))
        if missing:
            print(f"  注意  教材で使う種類が記録されていません: {', '.join(sorted(missing))}")
            print("        → この種類の違反は検知されません（04・05 章の一部が動きません）。講師に相談してください。")
    if not recording:
        print("  注意  レコーダーが止まっています。止まっているとルールが評価されません。")
    print("        → CDK ではレコーダーを作りません（enableConfigRecorder=false）。1 つのリージョンに 1 つしか作れないため")
    return False


def check_security_hub(managed_by_stack: bool) -> bool:
    """推奨値（enableSecurityHub）を返す。"""
    sh = boto3.client("securityhub", region_name=REGION)
    print("■ AWS Security Hub")
    try:
        hub = sh.describe_hub()
        print(f"  {mark(managed_by_stack)}  Security Hub CSPM はすでに有効です（有効にした日時: {hub.get('SubscribedAt', '?')}）")
        if managed_by_stack:
            print("        ↑ これは教材のスタックが有効にしたものです → true のままにします")
            return True
        print("        → CDK では有効にしません（enableSecurityHub=false）")
        return False
    except ClientError as e:
        if code(e) in ("InvalidAccessException", "ResourceNotFoundException"):
            print("  OK    Security Hub CSPM はまだ有効ではありません → この教材で有効にします（標準は自動で有効にしません）")
            return True
        print(f"  注意  確認できませんでした（{code(e)}）→ 念のため false を推奨します")
        return False


def check_bootstrap() -> None:
    print("■ CDK のブートストラップ")
    for region in (REGION, "us-east-1"):
        cfn = boto3.client("cloudformation", region_name=region)
        try:
            cfn.describe_stacks(StackName="CDKToolkit")
            print(f"  OK    {region} はブートストラップ済みです")
        except ClientError:
            print(f"  注意  {region} はまだです → 02 章の「npx cdk bootstrap」を実行してください")


def main() -> None:
    try:
        check_identity()
    except NoCredentialsError:
        raise SystemExit("AWS の認証情報が見つかりません。02 章の手順で設定してください。")
    ours = our_stack_outputs()
    if ours:
        print(f"  （教材のスタック {STACK_NAME} はすでにあります）")
    in_org = check_organizations()
    rec = {
        "enableGuardDuty": check_guardduty(ours.get("ManagedGuardDuty") == "true"),
        "enableConfigRecorder": check_config(ours.get("ManagedConfigRecorder") == "true"),
        "enableSecurityHub": check_security_hub(ours.get("ManagedSecurityHub") == "true"),
    }
    check_bootstrap()

    print()
    print("=" * 64)
    print("推奨の設定（infra/cdk.json の context をこの値にしてください）")
    print("=" * 64)
    for k, v in rec.items():
        print(f'  "{k}": {json.dumps(v)},')
    print()
    print("コマンドで渡す場合（毎回同じ値を渡すこと）:")
    print("  npx cdk deploy --all " + " ".join(f"-c {k}={str(v).lower()}" for k, v in rec.items()))
    if in_org:
        print()
        print("★ Organizations の配下のアカウントです。この教材は自分専用の学習用アカウントで実習してください。")


if __name__ == "__main__":
    main()
