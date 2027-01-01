"""道具に共通の部品：AWS への接続と、スタックの出力の読み取り"""
import argparse
import sys

import boto3
from botocore.exceptions import (ClientError, LoginError, MissingDependencyException, NoCredentialsError, NoRegionError,
                                 PartialCredentialsError, ProfileNotFound, SSOError, TokenRetrievalError)

REGION = "ap-northeast-1"
STACKS = {n: f"OnpremMigration{n}" for n in ("Network", "OldServer", "Dns", "Aws", "Dms")}


def parser(description):
    p = argparse.ArgumentParser(description=description)
    p.add_argument("--profile", help="使うプロファイルの名前（AWS_PROFILE を設定していれば要らない）")
    return p


def session(profile=None):
    return boto3.Session(profile_name=profile, region_name=REGION)


def outputs(sess, name):
    """スタックの出力を辞書で返す。まだデプロイしていなければ、案内を出して終わる"""
    stack = STACKS[name]
    try:
        found = sess.client("cloudformation").describe_stacks(StackName=stack)["Stacks"][0]
    except ClientError as error:
        if "does not exist" in str(error):
            raise SystemExit(f"{stack} がまだありません。先にデプロイしてください")
        raise
    return {o["OutputKey"]: o["OutputValue"] for o in found.get("Outputs", [])}


def guarded(main):
    """認証情報がないときに、長いエラーの代わりに案内を出す"""
    try:
        sys.exit(main())
    except MissingDependencyException:
        raise SystemExit("認証情報を読む部品が足りません。pip install -r tools/requirements.txt をもう一度実行してください")
    # LoginError は aws login、SSOError は aws sso login の期限切れなど
    except (NoCredentialsError, PartialCredentialsError, NoRegionError, ProfileNotFound, TokenRetrievalError, LoginError, SSOError) as error:
        raise SystemExit(f"AWS の認証情報が使えません（{error}）。02 章の方法でサインインし直してください")
    except ClientError as error:
        code = error.response["Error"]["Code"]
        if code in ("ExpiredToken", "ExpiredTokenException", "InvalidClientTokenId", "UnrecognizedClientException"):
            raise SystemExit("AWS の認証情報の期限が切れています。02 章の方法でサインインし直してください")
        raise SystemExit(f"AWS からエラーが返りました: {code}: {error.response['Error']['Message']}")
