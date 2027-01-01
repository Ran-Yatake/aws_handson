"""新しいサーバー用：Parameter Store と Secrets Manager の値から、アプリの ini を作る（root で動く）

アプリは今までどおり ini を読むだけ。「接続先をどこから持ってくるか」だけを、ここに閉じこめる。
systemd が、アプリを起動する直前に毎回動かす。
"""
import configparser
import json
import os
import sys
import tempfile

PREFIX = "/onprem-migration/app/"
OUTPUT = os.environ.get("ASAGIRI_CONFIG", "/run/asagiri/app.ini")
RDS_CA = "/opt/asagiri/rds-ca.crt"
KEYS = ("server-label", "mode", "files-dir", "export-dir", "db-host", "db-name", "db-secret-id")


def build(ssm, secrets):
    """設定を集めて ConfigParser にする。足りない設定があれば、動き出す前に止める"""
    values = {}
    for page in ssm.get_paginator("get_parameters_by_path").paginate(Path=PREFIX):
        for p in page["Parameters"]:
            values[p["Name"][len(PREFIX):]] = p["Value"]
    missing = [k for k in KEYS if k not in values]
    if missing:
        raise SystemExit(f"Parameter Store に足りない設定があります: {', '.join(missing)}")
    secret = json.loads(secrets.get_secret_value(SecretId=values["db-secret-id"])["SecretString"])
    parser = configparser.ConfigParser(interpolation=None)
    parser["app"] = {
        "server_label": values["server-label"],
        "mode": values["mode"],
        "files_dir": values["files-dir"],
        "export_dir": values["export-dir"],
    }
    parser["db"] = {
        "host": values["db-host"],
        "port": "3306",
        "name": values["db-name"],
        "user": secret["username"],
        "password": secret["password"],
        "ssl_ca": RDS_CA,
    }
    return parser


def give_to_group(path, group):
    """持ち主は root、グループはアプリ。アプリは読めるが書けず、ほかの人は読めない"""
    import grp  # Linux だけにある

    os.chown(path, 0, grp.getgrnam(group).gr_gid)
    os.chmod(path, 0o640)


def write(parser, path, group="asagiri", protect=give_to_group):
    """自分だけが読める一時ファイルに書いてから、一度に入れかえる（書きかけの ini を読ませない）"""
    handle, temporary = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".app-ini-")
    try:
        with open(handle, "w", encoding="utf-8") as f:
            parser.write(f)
        protect(temporary, group)
        os.replace(temporary, path)
    except BaseException:
        os.unlink(temporary)
        raise


if __name__ == "__main__":
    import boto3

    write(build(boto3.client("ssm"), boto3.client("secretsmanager")), OUTPUT)
    print(f"{OUTPUT} を作りました", file=sys.stderr)
