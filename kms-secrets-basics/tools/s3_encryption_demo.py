"""S3 の暗号化の種類を比べる／ロールを切り替えて読めるかを試す

使い方:
  python s3_encryption_demo.py upload --bucket <バケット名> --key alias/aoba-dental-key
  python s3_encryption_demo.py list   --bucket <バケット名>
  python s3_encryption_demo.py read   --bucket <バケット名> --role aoba-reception-role

upload は、同じダミーの CSV を、暗号化の種類を変えて demo/ の下に置きます。
"""
import argparse
import os
import pathlib
import sys

import boto3
from botocore.exceptions import ClientError

SAMPLE = pathlib.Path(__file__).parent / "sample_data" / "patients_dummy.csv"


def short(e: ClientError) -> str:
    err = e.response["Error"]
    return f"{err['Code']}: {err.get('Message', '')}"


def upload(s3, kms, bucket: str, key_id: str) -> None:
    key_arn = kms.describe_key(KeyId=key_id)["KeyMetadata"]["Arn"]
    body = SAMPLE.read_bytes()
    cases = [
        ("demo/1-sse-s3.csv", "SSE-S3", {"ServerSideEncryption": "AES256"}),
        ("demo/2-sse-kms-aws-managed.csv", "SSE-KMS（aws/s3）", {"ServerSideEncryption": "aws:kms"}),
        ("demo/3-sse-kms-customer.csv", "SSE-KMS（自分のキー）",
         {"ServerSideEncryption": "aws:kms", "SSEKMSKeyId": key_arn}),
        ("demo/4-dsse-kms.csv", "DSSE-KMS（自分のキー）",
         {"ServerSideEncryption": "aws:kms:dsse", "SSEKMSKeyId": key_arn}),
        # SSE-C：鍵を自分で用意して、リクエストのたびに渡す。鍵は保存しないので、置けても二度と読めない
        ("demo/5-sse-c.csv", "SSE-C", {"SSECustomerAlgorithm": "AES256", "SSECustomerKey": os.urandom(32)}),
    ]
    for name, label, extra in cases:
        try:
            s3.put_object(Bucket=bucket, Key=name, Body=body, ContentType="text/csv; charset=utf-8", **extra)
            print(f"○ {label}: {name}")
        except ClientError as e:
            print(f"× {label}: {name}\n    {short(e)}")


def show(s3, bucket: str) -> None:
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket):
        for obj in page.get("Contents", []):
            try:
                h = s3.head_object(Bucket=bucket, Key=obj["Key"])
            except ClientError as e:
                print(f"{obj['Key']}\n    見られません（{e.response['Error']['Code']}）")
                continue
            print(obj["Key"])
            print(f"    暗号化: {h.get('ServerSideEncryption', '-')}  バケットキー: {h.get('BucketKeyEnabled', False)}")
            if h.get("SSEKMSKeyId"):
                print(f"    キー ID: {h['SSEKMSKeyId'].rsplit('/', 1)[-1]}")


def read(session, bucket: str, role: str | None) -> None:
    if role:
        sts = session.client("sts")
        account = sts.get_caller_identity()["Account"]
        cred = sts.assume_role(RoleArn=f"arn:aws:iam::{account}:role/{role}", RoleSessionName="kms-demo")["Credentials"]
        s3 = boto3.client("s3", region_name=session.region_name, aws_access_key_id=cred["AccessKeyId"],
                          aws_secret_access_key=cred["SecretAccessKey"], aws_session_token=cred["SessionToken"])
        print(f"ロール {role} に切り替えて読みます\n")
    else:
        s3 = session.client("s3")
        print("いまの認証情報で読みます\n")
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket):
        for obj in page.get("Contents", []):
            try:
                size = len(s3.get_object(Bucket=bucket, Key=obj["Key"])["Body"].read())
                print(f"○ 読めた   {obj['Key']}（{size} バイト）")
            except ClientError as e:
                print(f"× 読めない {obj['Key']}\n    {short(e)}")


def main() -> None:
    p = argparse.ArgumentParser(description="S3 の暗号化の種類と権限を試す")
    p.add_argument("mode", choices=["upload", "list", "read"])
    p.add_argument("--bucket", required=True)
    p.add_argument("--key", default="alias/aoba-dental-key", help="自分の KMS キー（upload で使う）")
    p.add_argument("--role", help="切り替えるロールの名前（read で使う）")
    p.add_argument("--region", default="ap-northeast-1")
    args = p.parse_args()
    session = boto3.Session(region_name=args.region)
    try:
        if args.mode == "upload":
            upload(session.client("s3"), session.client("kms"), args.bucket, args.key)
        elif args.mode == "list":
            show(session.client("s3"), args.bucket)
        else:
            read(session, args.bucket, args.role)
    except ClientError as e:
        sys.exit(f"エラー: {short(e)}")


if __name__ == "__main__":
    main()
