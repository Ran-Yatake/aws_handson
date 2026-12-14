"""AppSync Events の HTTP エンドポイントにイベントを発行（publish）する小さなヘルパー。

発行は IAM 認証（SigV4 署名）で行う。ブラウザに配る API キーでは発行できないようにしている（06 章）。
"""

import json
import os
import urllib.request

import boto3
from botocore.auth import SigV4Auth
from botocore.awsrequest import AWSRequest

HTTP_DNS = os.environ["EVENTS_HTTP_DNS"]
URL = f"https://{HTTP_DNS}/event"
REGION = os.environ.get("AWS_REGION", "ap-northeast-1")
MAX_EVENTS_PER_REQUEST = 5  # 1 回の発行で送れるイベントは 5 個まで

_session = boto3.session.Session()


def publish(channel, events):
    """events（dict のリスト）を channel に発行する。成功したイベントの数を返す。"""
    ok = 0
    for i in range(0, len(events), MAX_EVENTS_PER_REQUEST):
        chunk = events[i:i + MAX_EVENTS_PER_REQUEST]
        # 各イベントは「JSON の文字列」にして送る決まり
        body = json.dumps(
            {"channel": channel, "events": [json.dumps(e, ensure_ascii=False) for e in chunk]},
            ensure_ascii=False,
        ).encode("utf-8")

        # Lambda の IAM ロールの認証情報で、リクエストに SigV4 の署名を付ける
        request = AWSRequest(method="POST", url=URL, data=body,
                             headers={"content-type": "application/json", "host": HTTP_DNS})
        SigV4Auth(_session.get_credentials().get_frozen_credentials(), "appsync", REGION).add_auth(request)

        req = urllib.request.Request(URL, data=body, headers=dict(request.headers.items()), method="POST")
        with urllib.request.urlopen(req, timeout=5) as res:
            result = json.loads(res.read())
        ok += len(result.get("successful", []))
        if result.get("failed"):
            print(f"発行に失敗したイベントがあります: {result['failed']}")
    return ok
