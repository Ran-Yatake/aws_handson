"""KMS キーの使用履歴を、CloudTrail のイベント履歴から一覧にする（読むだけ）

使い方:
  python key_history.py --key alias/aoba-dental-key
  python key_history.py --key alias/aoba-dental-key --minutes 180

イベントが出てくるまで、数分〜15 分ほどかかることがあります。
"""
import argparse
import json
import sys
from datetime import datetime, timedelta, timezone

import boto3
from botocore.exceptions import ClientError

JST = timezone(timedelta(hours=9))


def who(identity: dict) -> str:
    """だれが：ロールならロール名、ユーザーならユーザー名"""
    issuer = identity.get("sessionContext", {}).get("sessionIssuer", {}).get("userName")
    return issuer or identity.get("userName") or identity.get("type", "?")


def uses_key(detail: dict, key_id: str) -> bool:
    if any(key_id in (r.get("ARN") or "") for r in detail.get("resources") or []):
        return True
    params = detail.get("requestParameters") or {}
    # 失敗したときは resources が空のことがあるので、エラーメッセージも見る
    return key_id in str(params.get("keyId", "")) or key_id in str(detail.get("errorMessage", ""))


def main() -> None:
    p = argparse.ArgumentParser(description="KMS キーの使用履歴を見る（読むだけ）")
    p.add_argument("--key", default="alias/aoba-dental-key")
    p.add_argument("--minutes", type=int, default=120, help="何分前から見るか（既定 120）")
    p.add_argument("--region", default="ap-northeast-1")
    args = p.parse_args()

    try:
        key_id = boto3.client("kms", region_name=args.region).describe_key(KeyId=args.key)["KeyMetadata"]["KeyId"]
        trail = boto3.client("cloudtrail", region_name=args.region)
        pages = trail.get_paginator("lookup_events").paginate(
            LookupAttributes=[{"AttributeKey": "EventSource", "AttributeValue": "kms.amazonaws.com"}],
            StartTime=datetime.now(timezone.utc) - timedelta(minutes=args.minutes),
        )
        count = 0
        print(f"キー {key_id} の、直近 {args.minutes} 分の履歴（新しい順）\n")
        for page in pages:
            for ev in page["Events"]:
                d = json.loads(ev["CloudTrailEvent"])
                if not uses_key(d, key_id):
                    continue
                count += 1
                when = ev["EventTime"].astimezone(JST).strftime("%m/%d %H:%M:%S")
                mark = "×" if d.get("errorCode") else "○"
                via = d.get("userIdentity", {}).get("invokedBy") or "直接"
                print(f"{mark} {when}  {d['eventName']:<22} だれが={who(d.get('userIdentity', {}))}  経由={via}")
                context = (d.get("requestParameters") or {}).get("encryptionContext")
                if context:
                    print(f"      コンテキスト: {json.dumps(context, ensure_ascii=False)}")
                if d.get("errorCode"):
                    print(f"      エラー: {d['errorCode']}")
        print(f"\n{count} 件" if count else "まだ見つかりません。数分待ってから、もう一度実行してください。")
    except ClientError as e:
        sys.exit(f"エラー: {e.response['Error']['Code']}: {e.response['Error'].get('Message', '')}")


if __name__ == "__main__":
    main()
