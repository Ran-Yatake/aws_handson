"""エンベロープ暗号化の体験：ファイルを「データキー」で暗号化し、データキーを KMS キーで守る

使い方:
  python envelope_encrypt.py encrypt --key alias/aoba-dental-key --file sample_data/patients_dummy.csv
  python envelope_encrypt.py decrypt --file patients_dummy.enc.json
  python envelope_encrypt.py decrypt --file patients_dummy.enc.json --wrong-context   （わざと失敗させる）

平文のデータキーは、画面にもファイルにも出しません。
"""
import argparse
import base64
import json
import os
import pathlib
import sys

import boto3
from botocore.exceptions import ClientError
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def aad(context: dict) -> bytes:
    """暗号化コンテキストを、ファイルの暗号化にも結び付ける（追加認証データ）"""
    return json.dumps(context, sort_keys=True, ensure_ascii=False).encode("utf-8")


def encrypt(kms, key_id: str, source: pathlib.Path) -> pathlib.Path:
    plaintext = source.read_bytes()
    context = {"app": "aoba-dental", "file": source.name}  # 秘密ではない「ラベル」。CloudTrail にも残る

    # ① KMS にデータキーを作ってもらう（平文と、KMS キーで暗号化したものの 2 つが返る）
    res = kms.generate_data_key(KeyId=key_id, KeySpec="AES_256", EncryptionContext=context)
    data_key, encrypted_data_key = res["Plaintext"], res["CiphertextBlob"]
    print(f"① GenerateDataKey: 平文のデータキー {len(data_key)} バイト（表示しません）、"
          f"暗号化されたデータキー {len(encrypted_data_key)} バイト")

    # ② ファイルの中身は、自分の PC の中で、データキーを使って暗号化する（KMS には送らない）
    nonce = os.urandom(12)  # 毎回ちがう値にする
    ciphertext = AESGCM(data_key).encrypt(nonce, plaintext, aad(context))
    print(f"② PC の中で AES-256-GCM で暗号化: {len(plaintext)} バイト → {len(ciphertext)} バイト")

    # ③ 平文のデータキーは捨てる（変数を消すだけなので、メモリから完全に消える保証はない）
    del data_key, res
    print("③ 平文のデータキーを捨てました")

    # ④ 暗号文と「暗号化されたデータキー」を、いっしょに保存する
    out = pathlib.Path(source.stem + ".enc.json")
    out.write_text(json.dumps({
        "encryption_context": context,
        "encrypted_data_key": b64(encrypted_data_key),
        "nonce": b64(nonce),
        "ciphertext": b64(ciphertext),
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"④ {out} に保存しました")
    return out


def decrypt(kms, source: pathlib.Path, wrong_context: bool = False) -> pathlib.Path:
    doc = json.loads(source.read_text(encoding="utf-8"))
    context = dict(doc["encryption_context"])
    if wrong_context:
        context["app"] = "other-clinic"  # 暗号化したときと違うラベルにしてみる

    # ① 暗号化されたデータキーだけを KMS に送り、平文に戻してもらう
    data_key = kms.decrypt(
        CiphertextBlob=base64.b64decode(doc["encrypted_data_key"]), EncryptionContext=context)["Plaintext"]
    print("① Decrypt: 暗号化されたデータキーを、KMS が平文に戻しました")

    # ② ファイルの中身は、自分の PC の中で復号する
    plaintext = AESGCM(data_key).decrypt(
        base64.b64decode(doc["nonce"]), base64.b64decode(doc["ciphertext"]), aad(context))
    del data_key
    out = pathlib.Path("restored_" + context["file"])
    out.write_bytes(plaintext)
    print(f"② PC の中で復号し、{out} に保存しました")
    return out


def main() -> None:
    p = argparse.ArgumentParser(description="GenerateDataKey でエンベロープ暗号化を体験する")
    p.add_argument("mode", choices=["encrypt", "decrypt"])
    p.add_argument("--file", required=True, type=pathlib.Path)
    p.add_argument("--key", default="alias/aoba-dental-key", help="KMS キー（encrypt のときだけ使う）")
    p.add_argument("--wrong-context", action="store_true", help="わざと違う暗号化コンテキストで復号する")
    p.add_argument("--region", default="ap-northeast-1")
    args = p.parse_args()
    kms = boto3.client("kms", region_name=args.region)
    try:
        if args.mode == "encrypt":
            encrypt(kms, args.key, args.file)
        else:
            decrypt(kms, args.file, args.wrong_context)
    except ClientError as e:
        err = e.response["Error"]
        sys.exit(f"KMS のエラー: {err['Code']}\n  {err.get('Message', '')}")


if __name__ == "__main__":
    main()
