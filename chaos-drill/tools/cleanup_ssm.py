"""FIS のために SSM に登録したタスク（マネージドインスタンス）の「消し残り」を片付ける（08 章）。

タスクが止まるとき、SSM エージェントのサイドカーが自分で登録を消します。
ただし、AZ 障害の実験などでネットワークが切れたまま止まったタスクは、消せずに残ることがあります
（状態が ConnectionLost のまま残る。課金はされませんが、一覧が散らかります）。

    python cleanup_ssm.py          # この教材が登録したものを一覧にする（消さない）
    python cleanup_ssm.py --yes    # 一覧にしたものを消す（登録の解除・アクティベーションの削除）
"""
import argparse

import boto3

from stack_outputs import REGION

ssm = boto3.client("ssm", region_name=REGION)

ROLE_NAME = "chaos-drill-ssm-managed-instance"  # CDK の ⑦ で作ったロール


def managed_instances() -> list[dict]:
    out = []
    pages = ssm.get_paginator("describe_instance_information").paginate(
        Filters=[{"Key": "IamRole", "Values": [ROLE_NAME]}])
    for page in pages:
        out += page.get("InstanceInformationList", [])
    return out


def activations() -> list[dict]:
    out = []
    pages = ssm.get_paginator("describe_activations").paginate(
        Filters=[{"FilterKey": "IamRole", "FilterValues": [ROLE_NAME]}])
    for page in pages:
        out += page.get("ActivationList", [])
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="FIS 用の SSM の登録の消し残りを片付ける")
    parser.add_argument("--yes", action="store_true", help="一覧にしたものを消す")
    args = parser.parse_args()

    instances = managed_instances()
    acts = activations()
    print(f"■ マネージドインスタンス（ロール {ROLE_NAME}）: {len(instances)} 件")
    for i in instances:
        print(f"  {i['InstanceId']}  {i.get('PingStatus', '?'):<15} 最後の通信 {i.get('LastPingDateTime', '-')}")
    print(f"■ アクティベーション: {len(acts)} 件")
    for a in acts:
        print(f"  {a['ActivationId']}  登録数 {a.get('RegistrationsCount', 0)}  期限切れ {a.get('Expired', False)}")

    if not args.yes:
        if instances or acts:
            print("\n消すときは: python cleanup_ssm.py --yes")
            print("※ 動いているタスクの登録も消えます。実験をしないとき（08 章の cdk destroy のあと）に実行してください")
        return
    for i in instances:
        ssm.deregister_managed_instance(InstanceId=i["InstanceId"])
        print(f"登録を解除しました: {i['InstanceId']}")
    for a in acts:
        ssm.delete_activation(ActivationId=a["ActivationId"])
        print(f"アクティベーションを消しました: {a['ActivationId']}")


if __name__ == "__main__":
    main()
