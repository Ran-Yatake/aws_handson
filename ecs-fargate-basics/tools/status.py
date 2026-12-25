"""ECS サービスの様子（希望数・実行中・デプロイの状態・最近のイベント）を表示する。読むだけ。

使い方:
  python3 status.py                    # コンソール編（mamezo-cluster / mamezo-web-service）
  python3 status.py --watch 10         # 10 秒ごとに表示
  python3 status.py --cdk              # CDK 版（ecs-fargate-basics-*）
"""
import argparse
import sys
import time

import boto3
from botocore.exceptions import ClientError


def show(ecs, cluster: str, service: str) -> None:
    res = ecs.describe_services(cluster=cluster, services=[service])
    active = [s for s in res["services"] if s["status"] != "INACTIVE"]
    if not active:
        print(f"サービス {service} が見つかりません（クラスター {cluster}）。")
        return
    s = active[0]
    print(f"\n■ {time.strftime('%H:%M:%S')}  {service}  希望 {s['desiredCount']}  "
          f"実行中 {s['runningCount']}  保留中 {s['pendingCount']}")
    for d in s["deployments"]:
        print(f"  [{d['status']}] {d['taskDefinition'].rsplit('/', 1)[-1]}  "
              f"実行中 {d['runningCount']}/{d['desiredCount']}  失敗 {d.get('failedTasks', 0)}  "
              f"{d.get('rolloutState', '-')}")
    print("  最近のイベント:")
    for e in s["events"][:4]:
        print(f"    {e['createdAt'].astimezone():%H:%M:%S}  {e['message']}")


def main() -> None:
    p = argparse.ArgumentParser(description="ECS サービスの様子を表示する（読むだけ）")
    p.add_argument("--cdk", action="store_true", help="CDK 版のサービスを見る")
    p.add_argument("--cluster")
    p.add_argument("--service")
    p.add_argument("--region", default="ap-northeast-1")
    p.add_argument("--watch", type=int, metavar="秒", help="くり返し表示する間隔")
    args = p.parse_args()
    cluster = args.cluster or ("ecs-fargate-basics-cluster" if args.cdk else "mamezo-cluster")
    service = args.service or ("ecs-fargate-basics-service" if args.cdk else "mamezo-web-service")
    ecs = boto3.client("ecs", region_name=args.region)
    try:
        while True:
            show(ecs, cluster, service)
            if not args.watch:
                break
            time.sleep(max(5, args.watch))
    except KeyboardInterrupt:
        pass
    except ClientError as e:
        sys.exit(f"エラー: {e.response['Error']['Code']}: {e.response['Error']['Message']}")


if __name__ == "__main__":
    main()
