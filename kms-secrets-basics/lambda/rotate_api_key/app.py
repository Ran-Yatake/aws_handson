"""シークレットのローテーション用 Lambda（架空の API キーを入れ替える）

Secrets Manager が、同じトークン（新しい版の ID）で 4 回、順番に呼び出す。
  createSecret → setSecret → testSecret → finishSecret
同じ手順が 2 回呼ばれても困らないように書く（冪等）。

環境変数:
  VENDOR_PARAM  もしもし便が受け付けるキーの台帳（Parameter Store の String。ハッシュだけを置く）
"""
import hashlib
import json
import os

import boto3

VENDOR_PARAM = os.environ.get("VENDOR_PARAM", "/aoba-dental/vendor/accepted-key-hashes")

secrets = boto3.client("secretsmanager")
ssm = boto3.client("ssm")


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read_secret(arn: str, stage: str, token: str | None = None) -> dict:
    args = {"SecretId": arn, "VersionStage": stage}
    if token:
        args["VersionId"] = token
    return json.loads(secrets.get_secret_value(**args)["SecretString"])


def accepted_hashes() -> list[str]:
    value = ssm.get_parameter(Name=VENDOR_PARAM)["Parameter"]["Value"]
    return [h.strip() for h in value.split(",") if h.strip() and h.strip() != "NOT-REGISTERED"]


def create_secret(arn: str, token: str) -> None:
    """① 新しいキーを作り、AWSPENDING（準備中）の版として保存する"""
    current = read_secret(arn, "AWSCURRENT")
    try:
        read_secret(arn, "AWSPENDING", token)
        print("createSecret: 準備中の版はもうあります")
        return
    except secrets.exceptions.ResourceNotFoundException:
        pass
    random_part = secrets.get_random_password(PasswordLength=32, ExcludePunctuation=True)["RandomPassword"]
    new_value = {**current, "api_key": "DUMMY-" + random_part}
    secrets.put_secret_value(
        SecretId=arn,
        ClientRequestToken=token,
        SecretString=json.dumps(new_value),
        VersionStages=["AWSPENDING"],
    )
    print("createSecret: 新しいダミーのキーを AWSPENDING に保存しました")


def set_secret(arn: str, token: str) -> None:
    """② 相手のサービスに新しいキーを登録する（ここでは台帳のパラメータを書き換える）"""
    current = sha256(read_secret(arn, "AWSCURRENT")["api_key"])
    pending = sha256(read_secret(arn, "AWSPENDING", token)["api_key"])
    accepted = accepted_hashes()
    if accepted and current not in accepted:
        raise ValueError("いまのキーが、もしもし便に登録されていません。台帳の値を確かめてください")
    # 新旧の 2 つを有効にしておく。古いキーを覚えているアプリも、しばらくは動き続ける
    ssm.put_parameter(Name=VENDOR_PARAM, Value=f"{pending},{current}", Type="String", Overwrite=True)
    print("setSecret: 新しいキーを、もしもし便に登録しました")


def test_secret(arn: str, token: str) -> None:
    """③ 新しいキーで本当に使えるかを試す"""
    if sha256(read_secret(arn, "AWSPENDING", token)["api_key"]) not in accepted_hashes():
        raise ValueError("新しいキーが、もしもし便に受け付けられませんでした")
    print("testSecret: 新しいキーで使えることを確かめました")


def finish_secret(arn: str, token: str, versions: dict) -> None:
    """④ AWSCURRENT のラベルを新しい版に付け替える（前の版には AWSPREVIOUS が自動で付く）"""
    current = next((v for v, stages in versions.items() if "AWSCURRENT" in stages), None)
    if current == token:
        print("finishSecret: もう切り替わっています")
        return
    secrets.update_secret_version_stage(
        SecretId=arn, VersionStage="AWSCURRENT", MoveToVersionId=token, RemoveFromVersionId=current)
    print("finishSecret: 新しい版を AWSCURRENT にしました")


def handler(event, context):
    arn, token, step = event["SecretId"], event["ClientRequestToken"], event["Step"]
    info = secrets.describe_secret(SecretId=arn)
    versions = info.get("VersionIdsToStages", {})
    if not info.get("RotationEnabled"):
        raise ValueError("このシークレットは、ローテーションが有効になっていません")
    if token not in versions:
        raise ValueError("このトークンの版がありません")
    if "AWSCURRENT" in versions[token]:
        print("この版は、もう AWSCURRENT です")
        return
    if "AWSPENDING" not in versions[token]:
        raise ValueError("この版に AWSPENDING のラベルがありません")

    if step == "createSecret":
        create_secret(arn, token)
    elif step == "setSecret":
        set_secret(arn, token)
    elif step == "testSecret":
        test_secret(arn, token)
    elif step == "finishSecret":
        finish_secret(arn, token, versions)
    else:
        raise ValueError(f"知らない手順です: {step}")


# コンソールで関数を作ったときの既定のハンドラー名（lambda_function.lambda_handler）でも動くように
lambda_handler = handler
