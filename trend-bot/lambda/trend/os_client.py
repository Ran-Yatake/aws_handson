"""OpenSearch に HTTPS + Basic 認証でリクエストを送る小さなヘルパー。

外部ライブラリを使わず、Python 標準の urllib だけで書いている。
パスワードは Secrets Manager から取得し、Lambda の実行環境が生きている間はキャッシュする。
"""

import base64
import json
import os
import urllib.error
import urllib.request

import boto3

ENDPOINT = os.environ["OPENSEARCH_ENDPOINT"].rstrip("/")
SECRET_ARN = os.environ["SECRET_ARN"]
INDEX_NAME = os.environ.get("INDEX_NAME", "posts")

_auth_header = None


class OpenSearchError(Exception):
    def __init__(self, status, body):
        super().__init__(f"OpenSearch がエラーを返しました: HTTP {status} {body[:500]}")
        self.status = status


def _authorization():
    global _auth_header
    if _auth_header is None:
        secret = json.loads(boto3.client("secretsmanager").get_secret_value(SecretId=SECRET_ARN)["SecretString"])
        token = base64.b64encode(f"{secret['username']}:{secret['password']}".encode()).decode()
        _auth_header = f"Basic {token}"
    return _auth_header


def request(method, path, body=None, ndjson=None):
    """OpenSearch の REST API を呼ぶ。body は dict、ndjson は 1 行 1 JSON の文字列（_bulk 用）。"""
    if ndjson is not None:
        data, content_type = ndjson.encode("utf-8"), "application/x-ndjson"
    elif body is not None:
        data, content_type = json.dumps(body, ensure_ascii=False).encode("utf-8"), "application/json"
    else:
        data, content_type = None, "application/json"

    req = urllib.request.Request(f"{ENDPOINT}{path}", data=data, method=method)
    req.add_header("Authorization", _authorization())
    req.add_header("Content-Type", content_type)
    try:
        with urllib.request.urlopen(req, timeout=20) as res:
            return json.loads(res.read() or b"{}")
    except urllib.error.HTTPError as err:
        raise OpenSearchError(err.code, err.read().decode("utf-8", "replace")) from None


# インデックスの設計（マッピング）
# text 型 = 単語に分けて全文検索する / keyword 型 = そのままの値で集計・完全一致検索する
INDEX_DEFINITION = {
    "settings": {"number_of_shards": 1, "number_of_replicas": 0},  # ノードが 1 台なのでレプリカは 0
    "mappings": {
        "properties": {
            "id": {"type": "keyword"},
            "source": {"type": "keyword"},
            "lang": {"type": "keyword"},
            "text": {"type": "text", "analyzer": "kuromoji"},  # 日本語の形態素解析
            "url": {"type": "keyword"},
            "publishedAt": {"type": "date"},
            "collectedAt": {"type": "date"},
            "analyzedAt": {"type": "date"},
            "sentiment": {"type": "keyword"},
            "sentimentScore": {
                "properties": {
                    "positive": {"type": "float"},
                    "negative": {"type": "float"},
                    "neutral": {"type": "float"},
                    "mixed": {"type": "float"},
                }
            },
            "keyPhrases": {"type": "keyword"},
        }
    },
}


def ensure_index():
    """インデックスが無ければ作る。"""
    try:
        request("HEAD", f"/{INDEX_NAME}")
    except OpenSearchError as err:
        if err.status != 404:
            raise
        print(f"インデックス {INDEX_NAME} を作成します")
        request("PUT", f"/{INDEX_NAME}", INDEX_DEFINITION)
