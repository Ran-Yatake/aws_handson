"""今の検出・修復の様子をまとめて表で見る。

    python status.py            # 1 回表示する
    python status.py --watch    # 20 秒ごとに表示し直す（Ctrl + C で止める）
"""
import argparse
import time

import boto3
from botocore.exceptions import ClientError

from stack_outputs import REGION, get, tags_to_dict

ec2 = boto3.client("ec2", region_name=REGION)
s3 = boto3.client("s3", region_name=REGION)
iam = boto3.client("iam")
cfg = boto3.client("config", region_name=REGION)
gd = boto3.client("guardduty", region_name=REGION)
sfn = boto3.client("stepfunctions", region_name=REGION)

COMPLIANCE_JA = {"COMPLIANT": "準拠", "NON_COMPLIANT": "★違反", "NOT_APPLICABLE": "対象外",
                 "INSUFFICIENT_DATA": "評価待ち"}


def row(*cols, widths=(34, 14, 40)) -> str:
    return "  " + "".join(str(c).ljust(w) for c, w in zip(cols, widths))


def show_config() -> None:
    print("■ AWS Config のルール（教材のタグ付きリソースだけを評価）")
    names = get("ConfigRuleNames").split(",")
    try:
        res = cfg.describe_compliance_by_config_rule(ConfigRuleNames=names)["ComplianceByConfigRules"]
        by = {r["ConfigRuleName"]: r.get("Compliance", {}).get("ComplianceType", "INSUFFICIENT_DATA") for r in res}
    except ClientError as e:
        print(f"  取得できませんでした（{e.response['Error']['Code']}）")
        return
    for n in names:
        print(row(n.replace("security-auto-remediation-", ""), COMPLIANCE_JA.get(by.get(n), by.get(n, "?"))))


def show_resources() -> None:
    print("■ 練習用のリソース")
    sg = get("PracticeSecurityGroupId")
    rules = ec2.describe_security_group_rules(Filters=[{"Name": "group-id", "Values": [sg]}])["SecurityGroupRules"]
    world = [r for r in rules if not r.get("IsEgress") and (r.get("CidrIpv4") == "0.0.0.0/0" or r.get("CidrIpv6") == "::/0")]
    print(row("セキュリティグループ", "★開いている" if world else "閉じている", sg))

    bucket = get("PracticeBucketName")
    try:
        conf = s3.get_public_access_block(Bucket=bucket)["PublicAccessBlockConfiguration"]
        ok = len(conf) == 4 and all(conf.values())
    except ClientError:
        ok = False
    print(row("S3 パブリックアクセスブロック", "有効" if ok else "★外れている", bucket[:40]))

    user = get("PracticeUserName")
    keys = iam.list_access_keys(UserName=user)["AccessKeyMetadata"]
    pols = iam.list_user_policies(UserName=user)["PolicyNames"]
    state = "★鍵あり" if keys else "鍵なし"
    state += "・★ポリシー直付け" if pols else ""
    print(row("IAM ユーザー", state, user))

    iid = get("DummyInstanceId")
    if iid != "none":
        inst = [i for r in ec2.describe_instances(InstanceIds=[iid])["Reservations"] for i in r["Instances"]][0]
        groups = [g["GroupId"] for g in inst.get("SecurityGroups", [])]
        isolated = groups == [get("QuarantineSecurityGroupId")]
        print(row("ダミー EC2", ("★隔離中・" if isolated else "") + inst["State"]["Name"], iid))
        if tags_to_dict(inst.get("Tags")).get("PreviousSecurityGroups"):
            print(row("", "", "元の SG: " + tags_to_dict(inst["Tags"])["PreviousSecurityGroups"]))


def show_guardduty() -> None:
    print("■ GuardDuty の検出結果（アーカイブしていないもの）")
    ids = gd.list_detectors().get("DetectorIds", [])
    if not ids:
        print("  ディテクターがありません")
        return
    counts = {}
    for label, lo, hi in (("高（7〜）", 7, 11), ("中（4〜6.9）", 4, 7), ("低（〜3.9）", 0, 4)):
        res = gd.list_findings(DetectorId=ids[0], FindingCriteria={"Criterion": {
            "severity": {"GreaterThanOrEqual": lo, "LessThan": hi},
            "service.archived": {"Eq": ["false"]},
        }}, MaxResults=50)
        counts[label] = len(res.get("FindingIds", []))
    print("  " + "  ".join(f"{k}: {v} 件{'以上' if v == 50 else ''}" for k, v in counts.items()))


def show_executions() -> None:
    print("■ 承認フロー（Step Functions）の最近の実行")
    res = sfn.list_executions(stateMachineArn=get("StateMachineArn"), maxResults=5)["executions"]
    if not res:
        print("  まだありません")
    status_ja = {"RUNNING": "★承認待ち/実行中", "SUCCEEDED": "終了", "FAILED": "失敗", "TIMED_OUT": "時間切れ",
                 "ABORTED": "中止"}
    for e in res:
        print(row(e["startDate"].astimezone().strftime("%m/%d %H:%M:%S"), status_ja.get(e["status"], e["status"]),
                  e["name"][:40]))
    print(f"  DRY_RUN: {get('DryRun')}")


def show_all() -> None:
    print(time.strftime("=== %H:%M:%S の様子 ==="))
    show_config()
    show_resources()
    show_guardduty()
    show_executions()


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--watch", action="store_true")
    args = p.parse_args()
    if not args.watch:
        show_all()
        return
    try:
        while True:
            show_all()
            print()
            time.sleep(20)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
