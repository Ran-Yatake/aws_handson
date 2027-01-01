"""移行先の RDS に、ユーザーと「空の表」を用意する（新しいサーバーで動かす）

  sudo asagiri-prepare-target              はじめて用意する（2 回目は、ユーザーだけ直して終わる）
  sudo asagiri-prepare-target --recreate   移行先の表を中身ごと捨てて、空の表から作り直す

DMS はデータを運ぶ道具で、インデックス・外部キー・自動採番までは運ばない。
そこで、表の形は mariadb-dump で先に写しておき、DMS には中身だけを入れてもらう。
--recreate は、フルロードを最初からやり直すときに使う。先に DMS のタスクを止めておくこと。
"""
import argparse
import os
import re
import subprocess
import sys

import shared
from shared import DATABASE, EXCLUDED, RDS_CA, SOURCE_CA, SOURCE_HOST

CREATE_DATABASE = f"CREATE DATABASE IF NOT EXISTS {DATABASE} CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci"
DROP_DATABASE = f"DROP DATABASE IF EXISTS {DATABASE}"
APP_RIGHTS = "SELECT, INSERT, UPDATE, DELETE"
DMS_RIGHTS = "ALTER, CREATE, DROP, INDEX, INSERT, UPDATE, DELETE, SELECT, CREATE TEMPORARY TABLES"


def user_statements(app, dms):
    """(SQL, 値) のリスト。パスワードは SQL の文字列に混ぜず、値として渡す。%% は、値を入れたあとに % になる"""
    statements = [(CREATE_DATABASE, None)]
    for user in (app, dms):
        for verb in ("CREATE USER IF NOT EXISTS", "ALTER USER"):
            statements.append((f"{verb} %s@'10.60.%%' IDENTIFIED BY %s REQUIRE SSL", (user["username"], user["password"])))
    # DMS は、自分の記録を awsdms_control という別のデータベースに書く。
    # 公式の例は ALL PRIVILEGES だが、RDS の管理者は持っていない権限を渡せないので、表を扱う権限を並べて書く
    for rights, database, user in ((APP_RIGHTS, DATABASE, app), (DMS_RIGHTS, DATABASE, dms), (DMS_RIGHTS, "awsdms_control", dms)):
        statements.append((f"GRANT {rights} ON {database}.* TO %s@'10.60.%%'", (user["username"],)))
    return statements


def clean_schema(dump):
    """次に入る番号（AUTO_INCREMENT=3001 など）を消す。データが入るときに、DB が自分で決め直す"""
    return re.sub(r" AUTO_INCREMENT=\d+", "", dump)


def client(program, host, user, ca, *options, **run_options):
    """mariadb / mariadb-dump を動かす。パスワードは、プロセスの一覧に出ないように環境変数で渡す"""
    args = [program, f"--host={host}", f"--user={user['username']}", f"--ssl-ca={ca}", "--ssl-verify-server-cert",
            "--default-character-set=utf8mb4", *options]
    return subprocess.run(args, check=True, text=True, encoding="utf-8",
                          env={**os.environ, "MYSQL_PWD": user["password"]}, **run_options)


def dump_schema(source):
    """表の形だけを取り出す（中身は取らない）"""
    ignored = [f"--ignore-table={DATABASE}.{t}" for t in EXCLUDED]
    return client("mariadb-dump", SOURCE_HOST, source, SOURCE_CA, "--no-data", "--skip-lock-tables", "--no-tablespaces",
                  "--skip-add-drop-table", *ignored, DATABASE, stdout=subprocess.PIPE).stdout


def prepare(cur, app, dms, dump, load, recreate=False):
    """cur は RDS の管理者の接続。dump() で表の形を取り出し、load(sql) で RDS に入れる"""
    print("1/3 データベースとユーザーを作ります")
    for sql, values in user_statements(app, dms):
        cur.execute(sql, values)
    cur.execute("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = %s", (DATABASE,))
    existing = cur.fetchone()[0]
    if existing and not recreate:
        print(f"表はもう {existing} 個あります。何もせずに終わります（作り直すときは --recreate）")
        return 0

    print("2/3 古いサーバーから、表の形だけを取り出します（中身は取りません）")
    schema = clean_schema(dump())
    count = len(re.findall(r"^CREATE TABLE ", schema, re.M))
    if not count:
        print("表が 1 つも見つかりません。何も変えずに終わります")
        return 1

    print("3/3 RDS に、同じ形の空の表を作ります")
    if existing:
        cur.execute(DROP_DATABASE)
        cur.execute(CREATE_DATABASE)
    try:
        load(schema)
    except Exception:
        # 作りかけの（まだ空の）表を片付けて、もう一度動かせるようにする
        cur.execute(DROP_DATABASE)
        cur.execute(CREATE_DATABASE)
        raise
    print(f"できました。表の数: {count}")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--recreate", action="store_true", help="移行先の表を、中身ごと捨てて作り直す")
    parser.add_argument("--discard-new-orders", action="store_true",
                        help="切り替えのあとに入った注文も捨ててよいとき、--recreate と一緒に付ける（先に控えを取ること）")
    args = parser.parse_args(argv)
    import boto3

    ssm, secrets = boto3.client("ssm"), boto3.client("secretsmanager")
    if args.recreate and shared.parameter(ssm, "app/mode") != "readonly":  # --discard-new-orders でも断る
        raise SystemExit("新しいサーバーが書き込みを受け付けています（readonly ではありません）。"
                         "本物の注文が消えるおそれがあるので、作り直しません")
    # いまは readonly でも、前に書き込みを始めていたら、ここにしかない注文があるかもしれない
    if args.recreate and os.path.exists(shared.OPENED_FILE) and not args.discard_new_orders:
        raise SystemExit("新しいサーバーは、前に一度、書き込みを始めています。ここにしかない注文が消えるおそれがあるので、作り直しません。\n"
                         "RDS のスナップショットを取り、捨ててよいと決めた人に確かめてから、--recreate --discard-new-orders を付けてください")
    target_host = shared.parameter(ssm, "app/db-host")
    admin = shared.secret(secrets, shared.parameter(ssm, "target/master-secret-id"))
    source, dms, app = (shared.secret(secrets, f"onprem-migration/{n}") for n in ("source-dms", "target-dms", "app-db"))
    shared.save_source_ca(ssm)
    try:
        with shared.connect(target_host, admin, RDS_CA) as connection, connection.cursor() as cur:
            return prepare(cur, app, dms, dump=lambda: dump_schema(source), recreate=args.recreate,
                           load=lambda sql: client("mariadb", target_host, admin, RDS_CA, DATABASE, input=sql))
    except subprocess.CalledProcessError as error:
        print(f"{error.cmd[0]} が失敗しました。すぐ上のエラーを見て、直してからもう一度動かしてください")
        return 1


if __name__ == "__main__":
    sys.exit(main())
