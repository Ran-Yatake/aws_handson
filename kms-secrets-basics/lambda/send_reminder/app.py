"""予約リマインドを送る Lambda（架空のサービス「もしもし便」を呼ぶふりをする）

- API キーは、コードにも環境変数にも書かない。動くときに Secrets Manager から取る
- 取った値は少しの間だけメモリに置き、呼び出しの回数（料金と待ち時間）を減らす
- ログや戻り値に、キーそのものは絶対に出さない（指紋＝ハッシュの先頭 8 文字だけ）

環境変数:
  SECRET_ID        シークレットの名前（例: aoba-dental/reminder-api）
  VENDOR_PARAM     もしもし便が受け付けるキーの台帳（Parameter Store の String）
  SIGNATURE_PARAM  メッセージの署名用の値（Parameter Store の SecureString）。空なら使わない
  CACHE_SECONDS    シークレットを覚えておく秒数（既定 60）
"""
import hashlib
import json
import os
import time

import boto3

SECRET_ID = os.environ.get("SECRET_ID", "aoba-dental/reminder-api")
VENDOR_PARAM = os.environ.get("VENDOR_PARAM", "/aoba-dental/vendor/accepted-key-hashes")
SIGNATURE_PARAM = os.environ.get("SIGNATURE_PARAM", "")
CACHE_SECONDS = int(os.environ.get("CACHE_SECONDS", "60"))

secrets = boto3.client("secretsmanager")
ssm = boto3.client("ssm")

_cache = {"value": None, "version": "", "expires": 0.0}


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def get_api_key(force: bool = False):
    """シークレットを取る。戻り値は (API キー, バージョン ID, キャッシュを使ったか)"""
    now = time.time()
    if not force and _cache["value"] and now < _cache["expires"]:
        return _cache["value"], _cache["version"], True
    # VersionStage を指定しなければ AWSCURRENT（いまの版）が返る
    res = secrets.get_secret_value(SecretId=SECRET_ID)
    _cache["value"] = json.loads(res["SecretString"])["api_key"]
    _cache["version"] = res["VersionId"]
    _cache["expires"] = now + CACHE_SECONDS
    return _cache["value"], _cache["version"], False


def vendor_accepts(api_key: str) -> bool:
    """もしもし便の認証のまね：台帳に、このキーのハッシュがあるか"""
    accepted = ssm.get_parameter(Name=VENDOR_PARAM)["Parameter"]["Value"]
    return sha256(api_key) in [h.strip() for h in accepted.split(",")]


def handler(event, context):
    patient_id = str((event or {}).get("patient_id", "DUMMY-0001"))

    api_key, version, cached = get_api_key()
    ok = vendor_accepts(api_key)
    if not ok:
        # ローテーションの直後で、古いキーを覚えていたのかもしれない。1 回だけ取り直す
        print("キーが受け付けられなかったので、シークレットを取り直します")
        api_key, version, cached = get_api_key(force=True)
        ok = vendor_accepts(api_key)

    signed = False
    if ok and SIGNATURE_PARAM:
        # SecureString は WithDecryption=True で復号される（kms:Decrypt が必要）
        ssm.get_parameter(Name=SIGNATURE_PARAM, WithDecryption=True)
        signed = True

    result = {
        "status": "sent" if ok else "rejected",
        "patient_id": patient_id,
        "key_fingerprint": sha256(api_key)[:8],  # キーそのものは出さない
        "secret_version": version[:8],
        "from_cache": cached,
        "signed": signed,
    }
    print(json.dumps(result, ensure_ascii=False))
    return result


# コンソールで関数を作ったときの既定のハンドラー名（lambda_function.lambda_handler）でも動くように
lambda_handler = handler
