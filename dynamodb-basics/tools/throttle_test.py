"""プロビジョンドの小さなテーブル（1 WCU）に書き続けて、スロットリングを体験する。

使い方:
  python throttle_test.py                # kotori-lab-provisioned に、断られるまで書く

安全のため、名前に lab が付くテーブルにしか書かない。最大 1,500 回で止まる。
"""
import argparse
import sys
import time

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

import shopdata as sd

MAX_WRITES = 1500
THROTTLED = ("ProvisionedThroughputExceededException", "ThrottlingException")


def main() -> None:
    p = argparse.ArgumentParser(description="スロットリングを体験する")
    p.add_argument("--table", default="kotori-lab-provisioned")
    p.add_argument("--region", default=sd.REGION)
    args = p.parse_args()
    if "lab" not in args.table:
        sys.exit("名前に lab が付くテーブルだけで実行できます。")

    # ふだんは SDK が自動で再試行して隠してくれる。ここでは再試行を切って、エラーをそのまま見る
    client = boto3.client("dynamodb", region_name=args.region,
                          config=Config(retries={"total_max_attempts": 1}))
    t0, ok = time.perf_counter(), 0
    print("書き込みを始めます（1 件 1 KB 以下 = 1 WCU）…")
    for n in range(MAX_WRITES):
        try:
            client.put_item(TableName=args.table, Item={"id": {"S": f"item-{n:05d}"}})
            ok += 1
        except ClientError as e:
            if e.response["Error"]["Code"] not in THROTTLED:
                raise
            sec = time.perf_counter() - t0
            print(f"★ {ok} 件書いたところで断られました（{sec:.1f} 秒、平均 {ok / sec:.0f} 件/秒）")
            print(f"   {e.response['Error']['Code']}: {e.response['Error']['Message'][:90]}…")
            break
        if ok % 100 == 0:
            print(f"  {ok} 件")
    else:
        print(f"{MAX_WRITES} 件まで断られませんでした。キャパシティーの設定（1 WCU・Auto Scaling オフ）を確かめてください。")
        return

    print("\nSDK の自動の再試行を使うと、少し待って書き直してくれます:")
    retry = boto3.client("dynamodb", region_name=args.region,
                         config=Config(retries={"mode": "standard", "total_max_attempts": 10}))
    t0 = time.perf_counter()
    res = retry.put_item(TableName=args.table, Item={"id": {"S": "after-retry"}})
    print(f"○ 書けました（{time.perf_counter() - t0:.1f} 秒、再試行 {res['ResponseMetadata']['RetryAttempts']} 回）")


if __name__ == "__main__":
    main()
