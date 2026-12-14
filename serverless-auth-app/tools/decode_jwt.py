"""JWT（Cognito のトークン）の中身を表示する。署名は確かめない（中身を見るだけ）。

使い方:
    python decode_jwt.py            # トークンを貼り付ける（画面には表示されない）
"""
import base64
import getpass
import json
import sys
from datetime import datetime


def b64url_decode(part: str) -> bytes:
    return base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))


def main():
    token = sys.argv[1] if len(sys.argv) > 1 else getpass.getpass("トークンを貼り付けて Enter: ")
    token = token.strip()
    parts = token.split(".")
    if len(parts) != 3:
        raise SystemExit("JWT ではありません（. で区切られた 3 つの部分がありません）。")

    header = json.loads(b64url_decode(parts[0]))
    payload = json.loads(b64url_decode(parts[1]))
    print("=== ヘッダー（どの鍵・どの方式で署名したか）===")
    print(json.dumps(header, indent=2, ensure_ascii=False))
    print("\n=== ペイロード（クレーム）===")
    for key, value in payload.items():
        note = ""
        if key in ("exp", "iat", "auth_time"):
            note = f"  ← {datetime.fromtimestamp(value):%Y-%m-%d %H:%M:%S}"
        print(f"{key:18} {value}{note}")
    print("\n=== 署名 ===")
    print(f"{len(b64url_decode(parts[2]))} バイト（Cognito の秘密鍵で作られ、公開鍵 JWKS で確かめられる）")
    kind = payload.get("token_use")
    if kind == "access":
        print("\nこれは アクセストークン です（API に送るもの。aud はなく client_id と scope がある）。")
    elif kind == "id":
        print("\nこれは ID トークン です（ログインした人の情報。aud にクライアント ID が入っている）。")


if __name__ == "__main__":
    main()
