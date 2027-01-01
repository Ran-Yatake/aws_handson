#!/bin/bash
# 「社内の古いサーバー」を作る。Web アプリ・データベース・ファイル・夜のバッチを、1 台に全部入れる
# 引数：$1 = あとでファイルを写す先の S3 バケットの名前（バケットは、まだなくてよい）
source "$(dirname "$0")/common.sh"
hostnamectl set-hostname old-server

step "1/5 データベース（MariaDB 10.5。開発元のサポートは 2025 年 6 月に終わっている）"
dnf install -y mariadb105 mariadb105-server
systemctl enable --now mariadb

step "2/5 設定ファイル"
# パスワードが、そのまま書いてある。古いサーバーの「あるある」
mkdir -p /srv/asagiri/files /srv/asagiri/export
chown asagiri: /srv/asagiri/files /srv/asagiri/export
if [ ! -f /etc/asagiri/app.ini ]; then
  APP_PASSWORD=$(openssl rand -hex 16)
  (umask 077; cat > /etc/asagiri/app.ini.new <<INI
[app]
server_label = 古いサーバー（社内）
mode = normal
files_dir = /srv/asagiri/files
export_dir = /srv/asagiri/export

[db]
host = localhost
port = 3306
name = asagiri
user = asagiri_app
password = ${APP_PASSWORD}
INI
  )
  chown root:asagiri /etc/asagiri/app.ini.new
  chmod 640 /etc/asagiri/app.ini.new
  mv /etc/asagiri/app.ini.new /etc/asagiri/app.ini
fi
APP_PASSWORD=$(sed -n 's/^password = //p' /etc/asagiri/app.ini)
echo old > /etc/asagiri/kind

step "3/5 表とデータ"
# データを入れ終わった印がなければ、作りかけの DB を捨てて、最初から入れ直す
if [ ! -f /etc/asagiri/data-ready ]; then
  mysql -e "DROP DATABASE IF EXISTS asagiri; CREATE DATABASE asagiri CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci"
fi
# パスワードは標準入力で渡す。命令の引数に書くと、プロセスの一覧に見えてしまう
mysql <<SQL
CREATE USER IF NOT EXISTS 'asagiri_app'@'localhost' IDENTIFIED BY '${APP_PASSWORD}';
ALTER USER 'asagiri_app'@'localhost' IDENTIFIED BY '${APP_PASSWORD}';
GRANT SELECT, INSERT, UPDATE, DELETE ON asagiri.* TO 'asagiri_app'@'localhost';
SQL
if [ ! -f /etc/asagiri/data-ready ]; then
  mysql --default-character-set=utf8mb4 asagiri < /opt/asagiri/asagiri/schema.sql
  (cd /opt/asagiri && ASAGIRI_CONFIG=/etc/asagiri/app.ini runuser -u asagiri -- ./venv/bin/python -m asagiri.seed)
  touch /etc/asagiri/data-ready
fi

step "4/5 引き継ぎのメモ（わざと、書き忘れがある）"
cat > /opt/asagiri/HANDOVER.txt <<'MEMO'
注文台帳 引き継ぎメモ（最終更新 2021 年）
- Web アプリ : このサーバーの 80 番
- データベース : このサーバーの MariaDB。DB の名前は asagiri
- 再起動するときは systemctl restart asagiri
- ほかに動いているものは、とくにありません
MEMO

step "5/5 アプリ・夜のバッチ・引っ越しの道具"
write_service /etc/asagiri/app.ini ""
wait_for_app '"database":"ok"'
# 動かし直したときに、止めたはずのバッチがまた動き出さないよう、入れるのは 1 回だけ
if [ ! -f /etc/asagiri/batch-ready ]; then
  /usr/local/bin/asagiri-ctl batch-on
  touch /etc/asagiri/batch-ready
fi
add_tool asagiri-files /opt/asagiri/migration/files.py
echo "OLD SERVER READY"
