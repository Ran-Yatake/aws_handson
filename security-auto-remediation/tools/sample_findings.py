"""検出結果の練習：GuardDuty のサンプル検出結果と、教材用の「模擬の検出結果」を作る。

    python sample_findings.py guardduty          # GuardDuty のサンプルを数件作る（本物の GuardDuty の機能）
    python sample_findings.py mock-ec2           # ダミー EC2 を指す「模擬の検出結果」を送る → 承認フロー（07 章）
    python sample_findings.py mock-root-login    # 「ルートユーザーのサインイン」の模擬のイベントを送る（06 章）
    python sample_findings.py mock-stop-logging  # 「CloudTrail の記録の停止」の模擬のイベントを送る（06 章）

模擬のイベントは、source を独自の名前（hakoniwa.security-drill）にして EventBridge に送る。
本物（source が aws.〜）と区別でき、通知のメールにも【訓練】と付く。
"""
import argparse
import datetime as dt
import json
import uuid

import boto3

from stack_outputs import REGION, get

# 練習に使う GuardDuty の検出の種類（全部を作るとメールが大量に届くので、数件に絞る）
SAMPLE_TYPES = [
    "Recon:EC2/PortProbeUnprotectedPort",                         # EC2・低〜中
    "CryptoCurrency:EC2/BitcoinTool.B!DNS",                       # EC2・高
    "UnauthorizedAccess:IAMUser/InstanceCredentialExfiltration.OutsideAWS",  # アクセスキー・高
    "Policy:S3/BucketBlockPublicAccessDisabled",                  # S3・低
]


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def guardduty_samples(types: list[str]) -> None:
    gd = boto3.client("guardduty", region_name=REGION)
    ids = gd.list_detectors().get("DetectorIds", [])
    if not ids:
        raise SystemExit("GuardDuty のディテクターがありません。03 章のデプロイと preflight.py の結果を確認してください。")
    gd.create_sample_findings(DetectorId=ids[0], FindingTypes=types)
    print("GuardDuty のサンプル検出結果を作りました:")
    for t in types:
        print(f"  - {t}")
    print("\n数分以内にコンソールの GuardDuty →「検出結果」に [SAMPLE] として表示されます。")
    print("サンプルのインスタンス ID は実在しないので、承認フローに入っても「対象外（通知だけ）」で終わります。")


def put(detail_type: str, detail: dict) -> None:
    events = boto3.client("events", region_name=REGION)
    source = get("DrillEventSource")
    res = events.put_events(Entries=[{
        "Source": source,
        "DetailType": detail_type,
        "Detail": json.dumps(detail),
    }])
    if res.get("FailedEntryCount"):
        raise SystemExit(f"送信に失敗しました: {res['Entries']}")
    print(f"EventBridge に送りました（source={source}, detail-type={detail_type}）")
    print(f"イベント ID: {res['Entries'][0]['EventId']}")


def mock_ec2(severity: float) -> None:
    instance_id = get("DummyInstanceId")
    if instance_id == "none":
        raise SystemExit("ダミー EC2 がありません（createDummyInstance=false）。07 章の NOTE を見てください。")
    # GuardDuty の検出結果と同じ形（使う項目だけ）にする
    detail = {
        "schemaVersion": "2.0",
        "id": f"drill-{uuid.uuid4().hex}",
        "type": "Drill:EC2/SuspiciousOutboundTraffic",
        "title": "【訓練】ダミー EC2 から、ふだんと違う通信が見つかったという想定",
        "description": "これは教材用の模擬の検出結果です。実際の通信は発生していません。",
        "severity": severity,
        "region": REGION,
        "createdAt": now(),
        "updatedAt": now(),
        "resource": {
            "resourceType": "Instance",
            "instanceDetails": {"instanceId": instance_id, "instanceType": "t4g.nano"},
        },
        "service": {"serviceName": "drill", "additionalInfo": {"sample": False, "drill": True}},
    }
    put("GuardDuty Finding", detail)
    print(f"\n対象: {instance_id}（深刻度 {severity}）")
    if severity >= 7:
        print("深刻度が 7 以上なので、承認フロー（Step Functions）が動きます。承認のメールを待ってください。")
    else:
        print("深刻度が 7 未満なので、通知だけになります（承認フローは動きません）。")


def mock_root_login() -> None:
    put("AWS Console Sign In via CloudTrail", {
        "eventVersion": "1.08",
        "userIdentity": {"type": "Root", "arn": "arn:aws:iam::<account-id>:root"},
        "eventTime": now(),
        "eventSource": "signin.amazonaws.com",
        "eventName": "ConsoleLogin",
        "awsRegion": "us-east-1",
        "sourceIPAddress": "203.0.113.10",  # 説明用のアドレス（ドキュメント用に予約された範囲）
        "responseElements": {"ConsoleLogin": "Success"},
        "additionalEventData": {"MFAUsed": "No"},
    })


def mock_stop_logging() -> None:
    put("AWS API Call via CloudTrail", {
        "eventVersion": "1.08",
        "userIdentity": {"type": "IAMUser", "arn": "arn:aws:iam::<account-id>:user/drill-someone"},
        "eventTime": now(),
        "eventSource": "cloudtrail.amazonaws.com",
        "eventName": "StopLogging",
        "awsRegion": REGION,
        "sourceIPAddress": "198.51.100.20",  # 説明用のアドレス
        "requestParameters": {"name": "hakoniwa-main-trail"},
    })


def main() -> None:
    p = argparse.ArgumentParser(description="検出結果の練習")
    p.add_argument("kind", choices=["guardduty", "mock-ec2", "mock-root-login", "mock-stop-logging"])
    p.add_argument("--severity", type=float, default=8.0, help="mock-ec2 の深刻度（既定 8.0）")
    p.add_argument("--types", nargs="*", default=SAMPLE_TYPES, help="guardduty で作る検出の種類")
    args = p.parse_args()
    if args.kind == "guardduty":
        guardduty_samples(args.types)
    elif args.kind == "mock-ec2":
        mock_ec2(args.severity)
    elif args.kind == "mock-root-login":
        mock_root_login()
    else:
        mock_stop_logging()


if __name__ == "__main__":
    main()
