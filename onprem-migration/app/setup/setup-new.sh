#!/bin/bash
# 新しいアプリのサーバー。データベースは RDS、ファイルは S3 にあるので、このサーバーには大事なものを置かない
# 引数：$1 = ファイルを置く S3 バケットの名前
source "$(dirname "$0")/common.sh"
hostnamectl set-hostname new-server

step "1/4 表の形を写す命令（mariadb-dump・mariadb）と、S3 をフォルダに見せる道具"
# データベース本体（-server）は入れない
dnf install -y mariadb1011 mariadb1011-client-utils mount-s3
command -v mariadb
command -v mariadb-dump

step "2/4 RDS の認証局の証明書。接続の相手が本物の RDS かを、これで確かめる"
curl -fsSL --retry 3 -o /opt/asagiri/rds-ca.crt "https://truststore.pki.rds.amazonaws.com/${AWS_DEFAULT_REGION}/${AWS_DEFAULT_REGION}-bundle.pem"

step "3/4 S3 バケットを、フォルダとして見せる（Mountpoint for Amazon S3）"
OPTIONS="_netdev,nosuid,nodev,nofail,rw,allow-other,uid=$(id -u asagiri),gid=$(id -g asagiri),file-mode=0640,dir-mode=0750"
for name in files export; do
  folder=/srv/asagiri/$name
  # 下のフォルダは root のまま。S3 が見えていないときに、サーバーのディスクへ書いてしまうのを防ぐ
  mkdir -p "$folder"
  if ! grep -q " $folder " /etc/fstab; then
    echo "s3://${FILES_BUCKET}/$name/ $folder mount-s3 ${OPTIONS} 0 0" >> /etc/fstab
  fi
  systemctl daemon-reload
  mountpoint -q "$folder" || mount "$folder"
done

step "4/4 アプリと、引っ越しの道具"
echo new > /etc/asagiri/kind
# 起動のたびに、S3 が見えているかを確かめ、Parameter Store と Secrets Manager から設定を作る（+ は root で動かす印）
write_service /run/asagiri/app.ini "ExecStartPre=/usr/bin/mountpoint -q /srv/asagiri/files
ExecStartPre=+/opt/asagiri/venv/bin/python -m asagiri.sync_config"
# 表がまだないので、DB は error でよい。アプリが返事をすることだけを見る
wait_for_app '"database"'
add_tool asagiri-prepare-target /opt/asagiri/migration/prepare_target.py
add_tool asagiri-compare /opt/asagiri/migration/compare.py
add_tool asagiri-changes /opt/asagiri/migration/changes.py
# 夜のバッチは、まだ動かさない（切り替えが終わるまで、動くのは古いほうだけ）
echo "NEW SERVER READY"
