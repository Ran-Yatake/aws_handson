"""API を直接呼んで、認証と認可の結果（ステータスコード）を確かめる。

使い方の例:
    python call_api.py GET /api/health --no-token        # 認証なしのルート → 200
    python call_api.py GET /api/me --no-token            # トークンなし → 401
    python call_api.py GET /api/me                       # 正しいトークン → 200
    python call_api.py GET /api/me --tamper              # 中身を書き換えたトークン → 401
    python call_api.py GET /api/boards/<ボードID>/posts  # 自分がメンバーでないボード → 403
    python call_api.py GET /api/health --direct --no-token  # CloudFront を通らずに API Gateway を直接呼ぶ

トークンは、画面の「トークンを見る」→「アクセストークンをコピー」で取り、
実行したときの入力欄に貼り付けます（環境変数 ACCESS_TOKEN でも渡せます）。
"""
import argparse
import base64
import getpass
import json
import os
import urllib.error
import urllib.request

import stack_outputs


def tamper(token: str) -> str:
    """ペイロードの sub を別の値に書き換える（署名はそのまま）。偽物のトークンの実験用。"""
    header, payload, signature = token.split(".")
    data = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    data["sub"] = "00000000-0000-0000-0000-000000000000"
    new_payload = base64.urlsafe_b64encode(json.dumps(data).encode()).decode().rstrip("=")
    return f"{header}.{new_payload}.{signature}"


def main():
    parser = argparse.ArgumentParser(description="API を呼んでステータスコードを確かめる")
    parser.add_argument("method", choices=["GET", "POST", "PUT", "DELETE"])
    parser.add_argument("path", help="/api/ で始まるパス")
    parser.add_argument("--data", help="送る JSON（例: '{\"title\":\"x\",\"body\":\"y\"}'）")
    parser.add_argument("--no-token", action="store_true", help="Authorization ヘッダーを付けない")
    parser.add_argument("--tamper", action="store_true", help="トークンの中身を書き換えて送る")
    parser.add_argument("--direct", action="store_true", help="CloudFront を通らず、API Gateway の URL を直接呼ぶ")
    args = parser.parse_args()

    if args.direct:
        base = stack_outputs.get("ApiDirectUrl").rstrip("/")
    else:
        base = stack_outputs.get("SiteUrl").rstrip("/")
    url = base + args.path

    headers = {"Accept": "application/json"}
    if not args.no_token:
        token = os.environ.get("ACCESS_TOKEN") or getpass.getpass("アクセストークンを貼り付けて Enter（表示されません）: ")
        token = token.strip()
        if args.tamper:
            token = tamper(token)
        headers["Authorization"] = f"Bearer {token}"
    body = None
    if args.data:
        body = args.data.encode("utf-8")
        headers["Content-Type"] = "application/json"

    req = urllib.request.Request(url, data=body, headers=headers, method=args.method)
    print(f"{args.method} {url}")
    try:
        with urllib.request.urlopen(req, timeout=15) as res:
            status, text = res.status, res.read().decode("utf-8")
    except urllib.error.HTTPError as err:
        status, text = err.code, err.read().decode("utf-8", errors="replace")
    print(f"-> {status}")
    print(text[:1000])


if __name__ == "__main__":
    main()
