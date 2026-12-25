"""ダミーの API キーを、自分の PC で作る（AWS には接続しません）

作った値は、この教材の中だけで使う偽物です。どのサービスにもつながりません。

使い方:
  python make_dummy_key.py
"""
import hashlib
import secrets


def main() -> None:
    key = "DUMMY-" + secrets.token_hex(16)
    print("ダミーの API キー（Secrets Manager の api_key に貼る）:")
    print(f"  {key}")
    print()
    print("そのハッシュ（Parameter Store の accepted-key-hashes に貼る）:")
    print(f"  {hashlib.sha256(key.encode('utf-8')).hexdigest()}")
    print()
    print("ダミーの署名用の値（Parameter Store の message-signature に貼る）:")
    print(f"  DUMMY-SIGN-{secrets.token_hex(8)}")


if __name__ == "__main__":
    main()
