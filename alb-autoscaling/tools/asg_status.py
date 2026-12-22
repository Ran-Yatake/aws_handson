"""Auto Scaling グループの台数・インスタンス・ヘルスチェック・最近の活動を 1 画面で見る。

使い方:
    python asg_status.py                       # コンソールで作った hikari-asg を見る
    python asg_status.py --name alb-autoscaling-asg   # CDK で作ったほうを見る（07 章）
    python asg_status.py --watch               # 15 秒ごとに表示しなおす（Ctrl + C で止める）

読み取りの API だけを使います（何も変更しません）。
"""
import argparse
import sys
import time

import boto3
from botocore.exceptions import BotoCoreError, ClientError


def show(name: str, region: str) -> None:
    asg_client = boto3.client("autoscaling", region_name=region)
    elb_client = boto3.client("elbv2", region_name=region)

    groups = asg_client.describe_auto_scaling_groups(AutoScalingGroupNames=[name])["AutoScalingGroups"]
    if not groups:
        print(f"Auto Scaling グループ {name} が見つかりません（名前とリージョンを確かめてください）")
        return
    g = groups[0]
    print(f"=== {name}  （最小 {g['MinSize']} / 希望 {g['DesiredCapacity']} / 最大 {g['MaxSize']}）"
          f"  ヘルスチェック: {g['HealthCheckType']}・猶予 {g.get('HealthCheckGracePeriod', 0)} 秒")

    # インスタンスの一覧（ASG から見た状態）
    print("\n[インスタンス（ASG から見た状態）]")
    for i in sorted(g["Instances"], key=lambda x: x["AvailabilityZone"]):
        print(f"  {i['InstanceId']:<20} {i['AvailabilityZone']:<16} {i['LifecycleState']:<12} {i['HealthStatus']}")
    if not g["Instances"]:
        print("  （なし）")

    # ターゲットグループから見た状態（ALB のヘルスチェックの結果）
    for tg_arn in g.get("TargetGroupARNs", []):
        tg_name = tg_arn.split("/")[1]
        print(f"\n[ターゲットグループ {tg_name}（ALB から見た状態）]")
        targets = elb_client.describe_target_health(TargetGroupArn=tg_arn)["TargetHealthDescriptions"]
        for t in targets:
            h = t["TargetHealth"]
            reason = h.get("Reason", "")
            print(f"  {t['Target']['Id']:<20} port {t['Target'].get('Port', '-'):<5} {h['State']:<10} {reason}")
        if not targets:
            print("  （登録されたターゲットなし）")

    # 最近の活動（起動・終了の理由がわかる）
    print("\n[最近の活動（新しい順に 5 件）]")
    acts = asg_client.describe_scaling_activities(AutoScalingGroupName=name, MaxRecords=5)["Activities"]
    for a in acts:
        start = a["StartTime"].astimezone().strftime("%m/%d %H:%M:%S")
        print(f"  {start}  {a['StatusCode']:<12} {a['Description']}")
        cause = a.get("Cause", "")
        if cause:
            print(f"      理由: {cause[:160]}")


def main() -> int:
    p = argparse.ArgumentParser(description="Auto Scaling グループの様子を見る")
    p.add_argument("--name", default="hikari-asg", help="Auto Scaling グループの名前（既定 hikari-asg）")
    p.add_argument("--region", default="ap-northeast-1", help="リージョン（既定 ap-northeast-1）")
    p.add_argument("--watch", action="store_true", help="15 秒ごとに表示しなおす")
    args = p.parse_args()

    try:
        while True:
            show(args.name, args.region)
            if not args.watch:
                break
            time.sleep(15)
            print("\n" + "-" * 70 + "\n")
    except KeyboardInterrupt:
        print()
    except (ClientError, BotoCoreError) as e:
        print(f"AWS の呼び出しでエラーになりました: {e}")
        print("ヒント: 02 章の aws login / aws sts get-caller-identity で、認証情報を確かめてください。")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
