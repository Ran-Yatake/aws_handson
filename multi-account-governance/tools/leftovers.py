"""後片付けの確認：この教材（A コース）で作ったものが残っていないかを調べる。

★ 読むだけです。何も削除しません。削除は 09 章の手順で、自分で行います。
  管理アカウントの認証情報（aws login か aws sso login）で動かしてください。

  ★ … 残っている（消す作業が必要）
  ◇ … 待機中（閉鎖の手続きは済んでいる。待てばよい）
  ・ … 残っているが、料金はかからない（組織を続けるなら、そのままでよい）
  ？ … 調べられなかった（残っていないとは言えない）

使い方:
  python leftovers.py
  python leftovers.py --profile suzukake-admin
"""
from __future__ import annotations

import argparse
import sys

import boto3
from botocore.exceptions import BotoCoreError, ClientError

TOKYO, VIRGINIA = "ap-northeast-1", "us-east-1"
PREFIX = "suzukake"
CLOSING = {"PENDING_CLOSURE", "SUSPENDED", "CLOSED"}  # 閉鎖の手続きが済んでいる状態
POLICY_TYPES = {
    "SERVICE_CONTROL_POLICY": "SCP",
    "RESOURCE_CONTROL_POLICY": "RCP",
    "DECLARATIVE_POLICY_EC2": "EC2 の宣言型ポリシー",
    "TAG_POLICY": "タグポリシー",
}


class Report:
    def __init__(self):
        self.todo = self.waiting = self.unknown = 0

    def star(self, text: str) -> None:
        self.todo += 1
        print(f"  ★ {text}")

    def wait(self, text: str) -> None:
        self.waiting += 1
        print(f"  ◇ {text}")

    def info(self, text: str) -> None:
        print(f"  ・ {text}")

    def skip(self, text: str) -> None:
        """調べられなかった項目。「残っていない」と区別するために数える。"""
        self.unknown += 1
        print(f"  ？ {text}")


def code_of(err: ClientError) -> str:
    return err.response["Error"]["Code"]


def check_organization(session, r: Report) -> None:
    org = session.client("organizations", region_name=VIRGINIA)
    print("■ 組織（AWS Organizations）")
    try:
        info = org.describe_organization()["Organization"]
    except ClientError as e:
        if code_of(e) == "AWSOrganizationsNotInUseException":
            print("  なし（どの組織にも入っていません）")
            return
        raise
    management = info["MasterAccountId"]
    me = session.client("sts", region_name=TOKYO).get_caller_identity()["Account"]
    if me != management:
        r.skip("いま使っている認証情報は、管理アカウントのものではありません。管理アカウントで動かしてください。")
        return
    r.info(f"組織 {info['Id']} があります（組織そのものに料金はかかりません）")

    print("\n■ メンバーアカウント")
    members = 0
    for page in org.get_paginator("list_accounts").paginate():
        for a in page["Accounts"]:
            if a["Id"] == management:
                continue
            members += 1
            state = a.get("State") or a.get("Status")
            if state in CLOSING:
                r.wait(f"{a['Name']}（{a['Id']}） 状態={state}。完全に消えるまで最大 90 日ほど")
            else:
                r.star(f"{a['Name']}（{a['Id']}） 状態={state}。閉鎖していない。使わないなら閉鎖する")
    if not members:
        print("  なし")

    print("\n■ 自分で作った組織のポリシー")
    count = 0
    for kind, label in POLICY_TYPES.items():
        try:
            pages = list(org.get_paginator("list_policies").paginate(Filter=kind))
        except ClientError as e:
            r.skip(f"{label} は調べられませんでした: {code_of(e)}")
            continue
        for policy in (x for page in pages for x in page["Policies"] if not x["AwsManaged"]):
            count += 1
            targets = [t["Name"] for t in org.list_targets_for_policy(PolicyId=policy["Id"])["Targets"]]
            text = f"{label} {policy['Name']} 付け先={'、'.join(targets) or 'なし'}"
            if policy["Name"].startswith(PREFIX):
                r.star(text)
            else:
                r.info(text)
    if not count:
        print("  なし")

    print("\n■ 組織とつながっているサービス・委任管理者")
    for page in org.get_paginator("list_aws_service_access_for_organization").paginate():
        for s in page["EnabledServicePrincipals"]:
            r.info(f"信頼されたアクセス: {s['ServicePrincipal']}")
    for page in org.get_paginator("list_delegated_administrators").paginate():
        for d in page["DelegatedAdministrators"]:
            r.star(f"委任管理者: {d['Name']}（{d['Id']}） 閉鎖や削除の前に、登録を解除する")


def check_identity_center(session, r: Report) -> None:
    print("\n■ IAM Identity Center（東京）")
    found = session.client("sso-admin", region_name=TOKYO).list_instances()["Instances"]
    for i in found:
        r.info(f"インスタンス {i['InstanceArn']}（料金はかかりません。使わないなら 09 章の手順で削除）")
    if not found:
        print("  なし（別のリージョンで有効にした場合は、そのリージョンのコンソールで確かめてください）")


def check_logs(session, r: Report) -> None:
    print("\n■ CloudTrail の証跡")
    trails = session.client("cloudtrail", region_name=TOKYO).describe_trails(includeShadowTrails=True)["trailList"]
    hit = [t for t in trails if t["Name"].startswith(PREFIX)]
    for t in hit:
        r.star(f"{t['Name']}（組織の証跡={t.get('IsOrganizationTrail', False)}） バケット={t['S3BucketName']}")
    if not hit:
        print("  なし")
    if len(trails) > len(hit):
        r.info(f"ほかの証跡が {len(trails) - len(hit)} 本あります（2 本目からの記録は有料。覚えがあるか確かめてください）")

    print("\n■ ログのバケット（S3）")
    buckets = [b["Name"] for b in session.client("s3", region_name=TOKYO).list_buckets()["Buckets"]]
    buckets = [b for b in buckets if b.startswith(f"{PREFIX}-org-trail")]
    for b in buckets:
        r.star(f"{b}（中身があると、保存の料金がかかり続ける）")
    if not buckets:
        print("  なし")


def check_stacks_and_users(session, r: Report) -> None:
    print("\n■ CloudFormation のスタック")
    found = False
    for region in (VIRGINIA, TOKYO):
        cfn = session.client("cloudformation", region_name=region)
        for page in cfn.get_paginator("describe_stacks").paginate():
            for s in page["Stacks"]:
                if s["StackName"].lower().startswith(PREFIX):
                    found = True
                    r.star(f"{region}: {s['StackName']} 状態={s['StackStatus']}")
                elif s["StackName"] == "CDKToolkit":
                    r.info(f"{region}: CDKToolkit（ほかの教材でも使うので、残してかまいません）")
    if not found:
        print("  この教材のスタックはありません")

    print("\n■ 緊急用の IAM ユーザー")
    try:
        session.client("iam").get_user(UserName="breakglass-1")
        r.star("breakglass-1（組織をやめるなら消す。続けるなら、MFA の機器といっしょに管理する）")
    except ClientError as e:
        if code_of(e) != "NoSuchEntity":
            raise
        print("  なし")


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description="この教材のリソースの消し残りを調べる（読むだけ）")
    p.add_argument("--profile", help="AWS CLI のプロファイル名")
    args = p.parse_args()
    r = Report()
    try:
        session = boto3.Session(profile_name=args.profile)
        session.client("sts", region_name=TOKYO).get_caller_identity()
    except (BotoCoreError, ClientError) as e:
        print(f"AWS の認証情報を使えませんでした: {e}")
        print("サインインし直すか、09 章 4 節の NOTE を見てください。何も調べていません。")
        return 2
    for check in (check_organization, check_identity_center, check_logs, check_stacks_and_users):
        try:
            check(session, r)
        except ClientError as e:
            r.skip(f"調べられませんでした: {code_of(e)}（権限か、使っているアカウントを確かめてください）")
    print("\n----")
    print(f"消す作業が必要: {r.todo} 件 / 待機中: {r.waiting} 件")
    if r.unknown:
        print(f"調べられなかった項目が {r.unknown} 件あります。「？」の行を直してから、もう一度実行してください。")
    elif not r.todo:
        print("この教材の消し残りは見つかりませんでした。数日後に、請求の画面でも確かめましょう。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
