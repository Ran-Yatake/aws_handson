"""後片付けの確認：この教材で作ったものが残っていないかを調べる

★ 読むだけです。何も削除しません。調べられなかった項目は「残りなし」とは別に表示します。

  python leftovers.py
"""
from botocore.exceptions import BotoCoreError, ClientError, LoginError, NoCredentialsError, SSOError

import common

NAME = "onprem-migration"


def pages(client, operation, key, **params):
    for page in client.get_paginator(operation).paginate(**params):
        yield from page[key]


def checks(sess):
    """(見出し, 調べる関数, 補足) のリスト"""
    c = sess.client
    tag = [{"Name": "tag:Project", "Values": [NAME]}]
    return [
        ("DMS のレプリケーションインスタンス（時間課金）", lambda: [
            i["ReplicationInstanceIdentifier"] for i in pages(c("dms"), "describe_replication_instances", "ReplicationInstances")
            if i["ReplicationInstanceIdentifier"].startswith(NAME)], ""),
        ("RDS のデータベース（時間課金）", lambda: [
            d["DBInstanceIdentifier"] for d in pages(c("rds"), "describe_db_instances", "DBInstances")
            if d["DBInstanceIdentifier"].startswith(NAME)], ""),
        ("RDS の手動スナップショット", lambda: [
            d["DBSnapshotIdentifier"] for d in pages(c("rds"), "describe_db_snapshots", "DBSnapshots", SnapshotType="manual")
            if d["DBInstanceIdentifier"].startswith(NAME)], "自分で取ったものは、スタックと一緒には消えません"),
        ("EC2 のサーバー（時間課金）", lambda: [
            i["InstanceId"] for r in pages(c("ec2"), "describe_instances", "Reservations", Filters=tag)
            for i in r["Instances"] if i["State"]["Name"] != "terminated"], ""),
        ("VPC", lambda: [v["VpcId"] for v in pages(c("ec2"), "describe_vpcs", "Vpcs", Filters=tag)], ""),
        ("CloudFormation のスタック", lambda: [
            f"{s['StackName']}（{s['StackStatus']}）" for s in pages(c("cloudformation"), "list_stacks", "StackSummaries")
            if s["StackName"].startswith("OnpremMigration") and s["StackStatus"] != "DELETE_COMPLETE"], ""),
        ("S3 バケット", lambda: [b["Name"] for b in c("s3").list_buckets()["Buckets"] if b["Name"].startswith(NAME)], ""),
        ("Secrets Manager のシークレット", lambda: [
            s["Name"] for s in pages(c("secretsmanager"), "list_secrets", "SecretList") if s["Name"].startswith(NAME + "/")], ""),
        ("Parameter Store の値", lambda: [
            p["Name"] for p in pages(c("ssm"), "describe_parameters", "Parameters",
                                     ParameterFilters=[{"Key": "Name", "Option": "BeginsWith", "Values": [f"/{NAME}/"]}])],
         "/onprem-migration/source/ca-cert は、古いサーバーが作ったので、手で消します"),
        ("CloudWatch のロググループ", lambda: [
            g["logGroupName"] for prefix in (f"dms-tasks-{NAME}", "/aws/lambda/OnpremMigration")
            for g in pages(c("logs"), "describe_log_groups", "logGroups", logGroupNamePrefix=prefix)], "スタックのあとから作られて、残ることがあります"),
        ("Route 53 のプライベートホストゾーン", lambda: [
            z["Name"] for z in pages(c("route53"), "list_hosted_zones", "HostedZones") if z["Name"] == "asagiri.internal."], ""),
        ("DMS 用の IAM ロール", lambda: [
            r["RoleName"] for r in pages(c("iam"), "list_roles", "Roles") if r["RoleName"] in ("dms-vpc-role", "dms-cloudwatch-logs-role")],
         "この教材の前からあったロールなら、消さないでください"),
    ]


def report(items, out=print):
    """(残り, 調べられなかった数) を返す"""
    left = unknown = 0
    for title, check, note in items:
        try:
            found = check()
        except (NoCredentialsError, LoginError, SSOError):  # 途中で期限が切れたときは、案内を出して終わる
            raise
        except (ClientError, BotoCoreError) as error:
            reason = error.response["Error"]["Code"] if isinstance(error, ClientError) else type(error).__name__
            out(f"？ {title}: 調べられませんでした（{reason}）")
            unknown += 1
            continue
        if found:
            left += len(found)
            out(f"× {title}: {len(found)} 個残っています" + (f"（{note}）" if note else ""))
            for name in found:
                out(f"    - {name}")
        else:
            out(f"○ {title}: 残りなし")
    out("")
    if left:
        out(f"{left} 個残っています。10 章の順番で消してください")
    if unknown:
        out(f"{unknown} 項目は調べられませんでした。権限を確かめるか、コンソールで見てください")
    if not left and not unknown:
        out("すべて片付いています")
    return left, unknown


def main():
    args = common.parser("後片付けの確認（読むだけ）").parse_args()
    sess = common.session(args.profile)
    sess.client("sts").get_caller_identity()  # 認証情報が使えないときは、ここで案内を出して終わる
    left, unknown = report(checks(sess))
    return 1 if left or unknown else 0


if __name__ == "__main__":
    common.guarded(main)
