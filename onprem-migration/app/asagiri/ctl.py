"""サーバーの切り替えスイッチ。古いサーバーでも、新しいサーバーでも、同じ命令で使える

  sudo asagiri-ctl show        いまの状態を見る
  sudo asagiri-ctl readonly    書き込みを止める
  sudo asagiri-ctl normal      書き込みを再開する
  sudo asagiri-ctl batch-off   夜のバッチを止める
  sudo asagiri-ctl batch-on    夜のバッチを動かす
"""
import configparser
import os
import shutil
import subprocess
import sys

KIND_FILE = "/etc/asagiri/kind"  # old か new
OLD_INI = "/etc/asagiri/app.ini"
NEW_INI = "/run/asagiri/app.ini"
CRON_FILE = "/etc/cron.d/asagiri"
OPENED_FILE = "/etc/asagiri/opened"  # 新しいサーバーだけ。migration/shared.py と同じ場所
CRON_TEXT = (
    "# 毎日 2:00 に、前の日の注文を集計して、倉庫に渡す CSV を書く\n"
    "0 2 * * * asagiri ASAGIRI_CONFIG={ini} PYTHONPATH=/opt/asagiri "
    "/opt/asagiri/venv/bin/python -m asagiri.nightly >> /var/log/asagiri-nightly.log 2>&1\n"
)
MODE_PARAMETER = "/onprem-migration/app/mode"


def mysql(sql):
    """古いサーバーの中の MariaDB に、管理者として命令する"""
    return subprocess.run(["mysql", "-N", "-e", sql], check=True, stdout=subprocess.PIPE, text=True).stdout.strip()


def rewrite_mode(path, mode):
    """ini の mode の行だけを変える。持ち主と権限を引き継いだファイルを作って、一度に入れかえる"""
    with open(path, encoding="utf-8") as f:
        lines = f.read().splitlines()
    if not any(line.split("=")[0].strip() == "mode" for line in lines):
        raise SystemExit(f"{path} に mode の行がありません")
    lines = [f"mode = {mode}" if line.split("=")[0].strip() == "mode" else line for line in lines]
    temporary = path + ".new"
    with open(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    if hasattr(os, "chown"):
        owner = os.stat(path)
        os.chown(temporary, owner.st_uid, owner.st_gid)
    shutil.copymode(path, temporary)
    os.replace(temporary, path)


def set_mode_old(mode):
    """アプリと DB の両方で止める。止めるときはアプリが先、再開するときは DB が先"""
    if mode == "normal":
        mysql("SET GLOBAL read_only = OFF")
    rewrite_mode(OLD_INI, mode)
    if mode == "readonly":
        mysql("SET GLOBAL read_only = ON")


def set_mode_new(mode):
    """Parameter Store の値を変えてから、アプリを起動し直す（起動の直前に ini が作り直される）"""
    import boto3

    if mode == "normal":
        # 一度でも書き込みを始めた印。あとで readonly に戻しても残り、移行先の表を捨てる操作を断るために使う
        with open(OPENED_FILE, "a", encoding="utf-8"):
            pass
    boto3.client("ssm").put_parameter(Name=MODE_PARAMETER, Value=mode, Overwrite=True)
    subprocess.run(["systemctl", "restart", "asagiri"], check=True)


def set_batch(on, ini):
    if on:
        with open(CRON_FILE, "w", encoding="utf-8", newline="\n") as f:
            f.write(CRON_TEXT.format(ini=ini))
    elif os.path.exists(CRON_FILE):
        os.remove(CRON_FILE)


def show(kind, ini):
    parser = configparser.ConfigParser(interpolation=None)
    with open(ini, encoding="utf-8") as f:
        parser.read_file(f)
    print(f"サーバー     : {parser.get('app', 'server_label')}")
    print(f"アプリの状態 : {parser.get('app', 'mode')}")
    print(f"DB の接続先  : {parser.get('db', 'host')}")
    print(f"夜のバッチ   : {'動く' if os.path.exists(CRON_FILE) else '止まっている'}")
    if kind == "old":
        print(f"DB read_only : {'ON' if mysql('SELECT @@global.read_only') == '1' else 'OFF'}")


def main(command):
    if command not in ("show", "readonly", "normal", "batch-on", "batch-off"):
        raise SystemExit(__doc__)
    with open(KIND_FILE, encoding="utf-8") as f:
        kind = f.read().strip()
    ini = OLD_INI if kind == "old" else NEW_INI
    if command in ("readonly", "normal"):
        (set_mode_old if kind == "old" else set_mode_new)(command)
    elif command != "show":
        set_batch(command == "batch-on", ini)
    show(kind, ini)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "show")
