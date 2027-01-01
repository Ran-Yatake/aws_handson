"""prepare_target.py と compare.py に共通の部品（新しいサーバーで動く）"""
import json

DATABASE = "asagiri"
EXCLUDED = ("orders_2019_bak",)  # 計画書で「捨てる（Retire）」と決めた表
SOURCE_HOST = "old-server.asagiri.internal"
SOURCE_CA = "/etc/asagiri/source-ca.crt"
RDS_CA = "/opt/asagiri/rds-ca.crt"
OPENED_FILE = "/etc/asagiri/opened"  # 新しいほうで、一度でも書き込みを始めた印（asagiri-ctl normal が作る）


def parameter(ssm, name):
    return ssm.get_parameter(Name=f"/onprem-migration/{name}")["Parameter"]["Value"]


def secret(secrets, secret_id):
    """{"username": ..., "password": ...} を返す"""
    return json.loads(secrets.get_secret_value(SecretId=secret_id)["SecretString"])


def save_source_ca(ssm, path=SOURCE_CA):
    """古いサーバーの CA 証明書をファイルにする。作り直されているかもしれないので、毎回取り直す"""
    try:
        text = parameter(ssm, "source/ca-cert")
    except ssm.exceptions.ParameterNotFound:
        raise SystemExit("古いサーバーの証明書がまだありません。先に古いサーバーで prepare-source.sh を動かしてください")
    with open(path, "w", encoding="ascii", newline="\n") as f:
        f.write(text.strip() + "\n")
    return path


def connect(host, user, ca, **options):
    """TLS でつなぎ、相手の証明書と名前を確かめる"""
    import pymysql

    return pymysql.connect(
        host=host, user=user["username"], password=user["password"], charset="utf8mb4", connect_timeout=10,
        ssl_ca=ca, ssl_verify_cert=True, ssl_verify_identity=True, autocommit=True, **options,
    )
