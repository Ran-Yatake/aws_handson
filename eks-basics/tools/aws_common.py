"""tools の中の道具が共通で使う部品（学生が直接動かすものではありません）"""
import sys

import boto3
from botocore.exceptions import (
    ClientError, MissingDependencyException, NoCredentialsError, NoRegionError, ProfileNotFound,
    SSOTokenLoadError, TokenRetrievalError, UnauthorizedSSOTokenError,
)

CREDENTIAL_ERRORS = (NoCredentialsError, NoRegionError, ProfileNotFound, SSOTokenLoadError,
                     TokenRetrievalError, UnauthorizedSSOTokenError)
EXPIRED = {"ExpiredToken", "ExpiredTokenException", "InvalidClientTokenId", "UnrecognizedClientException",
           "RequestExpired", "AuthFailure"}
HELP = """認証情報を使えませんでした（{}）。次を確かめてから、もう一度実行してください。
  1. サインインし直す：aws sso login（または aws login）
  2. プロファイル名を付けた人は、AWS_PROFILE を設定する（02 章）
  3. 確かめる：aws sts get-caller-identity"""


def connect(region: str):
    """セッションと「いまの自分」を返す。認証情報がなければ、案内を出して終わる"""
    try:
        session = boto3.Session(region_name=region)
        return session, session.client("sts").get_caller_identity()
    except MissingDependencyException:
        sys.exit("aws login の認証情報を読む部品がありません。仮想環境で "
                 "pip install -r tools/requirements.txt をもう一度実行してください。")
    except CREDENTIAL_ERRORS as e:
        sys.exit(HELP.format(type(e).__name__))
    except ClientError as e:
        if e.response["Error"]["Code"] in EXPIRED:
            sys.exit(HELP.format(e.response["Error"]["Code"]))
        raise
    except Exception as e:  # aws login の期限切れなど、名前が増えていくものもまとめて案内する
        sys.exit(HELP.format(f"{type(e).__name__}: {e}"))
