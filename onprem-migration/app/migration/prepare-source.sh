#!/bin/bash
# 古いサーバーの MariaDB を、DMS が読める状態にする。データベースの再起動が 1 回ある（数秒）
# 使い方: sudo bash /opt/asagiri/migration/prepare-source.sh
# 途中で失敗しても、原因を直してから、もう一度動かせる
set -Eeuo pipefail
trap 'echo "★ 失敗しました: $LINENO 行目" >&2' ERR
if [ "$(id -u)" != 0 ]; then echo "sudo を付けて実行してください" >&2; exit 1; fi

NAME=old-server.asagiri.internal
DIR=/etc/asagiri/tls
AWS_DEFAULT_REGION=$(cat /etc/asagiri/region)
export AWS_DEFAULT_REGION

# うまくいったときは静かに、失敗したときだけ理由を出す
quiet() {
  local out
  out=$("$@" 2>&1) || { echo "$out" >&2; return 1; }
}

echo "1/4 通信を暗号化するための証明書を作ります"
mkdir -p "$DIR"
if [ ! -f "$DIR/ready" ]; then
  # 自分専用の認証局（CA）を作り、その CA で、データベースの証明書に署名する
  umask 077
  quiet openssl req -x509 -newkey rsa:2048 -nodes -days 90 -subj "/CN=Asagiri Internal CA" \
    -addext "keyUsage=critical,keyCertSign,cRLSign" -keyout "$DIR/ca-private" -out "$DIR/ca.crt"
  quiet openssl req -newkey rsa:2048 -nodes -subj "/CN=$NAME" -keyout "$DIR/server-private" -out "$DIR/server.csr"
  echo "subjectAltName=DNS:$NAME" > "$DIR/server.ext"
  quiet openssl x509 -req -in "$DIR/server.csr" -CA "$DIR/ca.crt" -CAkey "$DIR/ca-private" -CAcreateserial \
    -days 90 -extfile "$DIR/server.ext" -out "$DIR/server.crt"
  touch "$DIR/ready"
  umask 022
fi
# MariaDB が読むのは 3 つだけ。CA の秘密鍵は root だけが読める
chown root:mysql "$DIR" "$DIR/ca.crt" "$DIR/server.crt" "$DIR/server-private"
chmod 750 "$DIR"
chmod 640 "$DIR/ca.crt" "$DIR/server.crt" "$DIR/server-private"

echo "2/4 変更の記録（バイナリログ）を、行の単位で残す設定にします"
cat > /etc/my.cnf.d/zz-migration.cnf <<CNF
[mariadb]
server_id = 1
log_bin = asagiri-bin
binlog_format = ROW
binlog_row_image = FULL
expire_logs_days = 3
ssl_ca = $DIR/ca.crt
ssl_cert = $DIR/server.crt
ssl_key = $DIR/server-private
CNF
systemctl restart mariadb
systemctl restart asagiri  # 再起動の前からの接続を残さない

echo "3/4 DMS が使う、読むだけのユーザーを作ります"
PASSWORD=$(aws secretsmanager get-secret-value --secret-id onprem-migration/source-dms --query SecretString --output text \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["password"])')
# パスワードは標準入力で渡す。命令の引数に書くと、プロセスの一覧に見えてしまう
mysql <<SQL
CREATE USER IF NOT EXISTS 'dms_source'@'10.60.%' IDENTIFIED BY '$PASSWORD' REQUIRE SSL;
ALTER USER 'dms_source'@'10.60.%' IDENTIFIED BY '$PASSWORD' REQUIRE SSL;
GRANT SELECT, SHOW VIEW, TRIGGER ON asagiri.* TO 'dms_source'@'10.60.%';
GRANT REPLICATION CLIENT, REPLICATION SLAVE ON *.* TO 'dms_source'@'10.60.%';
SQL

echo "4/4 CA の証明書（公開してよいほう）を、Parameter Store に置きます"
aws ssm put-parameter --name /onprem-migration/source/ca-cert --type String --overwrite --value "file://$DIR/ca.crt" >/dev/null

echo
echo "確認:"
mysql -t -e "SELECT @@log_bin AS log_bin, @@binlog_format AS format, @@binlog_row_image AS row_image, @@have_ssl AS tls"
# パスワードのハッシュ（変換した値）は、画面に出さない
mysql -t -e "SHOW GRANTS FOR 'dms_source'@'10.60.%'" | sed "s/BY PASSWORD '[^']*'/BY PASSWORD '***'/"
echo "SOURCE READY"
