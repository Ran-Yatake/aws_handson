#!/bin/bash
# 古いサーバーと新しいサーバーに共通の準備。setup-old.sh と setup-new.sh から読み込む
# 途中で失敗しても、原因を直してから、もう一度最初から動かせる
#
# ★ set -x（実行した命令を全部表示する設定）は使わない。パスワードまで記録に残るため
set -Eeuo pipefail
trap 'echo "★ 失敗しました: ${BASH_SOURCE[0]} の $LINENO 行目" >&2' ERR

step() { echo "== $(date +%H:%M:%S) $*"; }

mkdir -p /etc/asagiri
# 1 回目は user data から受け取り、控えておく。手で動かし直すときは、控えを使う
export AWS_DEFAULT_REGION="${AWS_DEFAULT_REGION:-$(cat /etc/asagiri/region)}"
echo "$AWS_DEFAULT_REGION" > /etc/asagiri/region
FILES_BUCKET="${1:-$(cat /etc/asagiri/files-bucket)}"
echo "$FILES_BUCKET" > /etc/asagiri/files-bucket

step "共通の準備: 時刻・Python・cron"
timedatectl set-timezone Asia/Tokyo
dnf install -y python3.12 python3.12-pip cronie
systemctl enable --now crond

id asagiri >/dev/null 2>&1 || useradd --system --user-group --home-dir /opt/asagiri --shell /sbin/nologin asagiri
python3.12 -m venv /opt/asagiri/venv
/opt/asagiri/venv/bin/pip install --quiet -r /opt/asagiri/requirements.txt

touch /var/log/asagiri-nightly.log
chown asagiri: /var/log/asagiri-nightly.log

# 道具を、短い名前で呼べるようにする。引数：命令の名前、Python に渡すもの
add_tool() {
  cat > "/usr/local/bin/$1" <<TOOL
#!/bin/bash
if [ "\$(id -u)" != 0 ]; then echo "sudo を付けて実行してください: sudo $1" >&2; exit 1; fi
export AWS_DEFAULT_REGION=${AWS_DEFAULT_REGION} PYTHONPATH=/opt/asagiri
exec /opt/asagiri/venv/bin/python $2 "\$@"
TOOL
  chmod 755 "/usr/local/bin/$1"
}
add_tool asagiri-ctl "-m asagiri.ctl"

# アプリを systemd に登録して起動する。引数：ini の場所、起動の前に動かす行（なければ空）
write_service() {
  cat > /etc/systemd/system/asagiri.service <<UNIT
[Unit]
Description=Asagiri order ledger
After=network-online.target mariadb.service
Wants=network-online.target

[Service]
User=asagiri
WorkingDirectory=/opt/asagiri
Environment=ASAGIRI_CONFIG=$1
Environment=AWS_DEFAULT_REGION=${AWS_DEFAULT_REGION}
RuntimeDirectory=asagiri
RuntimeDirectoryPreserve=yes
$2
ExecStart=/opt/asagiri/venv/bin/waitress-serve --listen=0.0.0.0:80 asagiri.web:app
AmbientCapabilities=CAP_NET_BIND_SERVICE
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
UNIT
  systemctl daemon-reload
  systemctl enable asagiri
  systemctl restart asagiri || true  # 1 回目に失敗しても systemd がやり直す。結果は wait_for_app で見る
}

# アプリが返事をするまで、最大 1 分待つ。引数：返事に入っているはずの文字
wait_for_app() {
  local body=""
  for _ in $(seq 30); do
    body=$(curl -fsS --max-time 5 http://localhost/api/status 2>/dev/null || true)
    if [[ "$body" == *"$1"* ]]; then return 0; fi
    sleep 2
  done
  echo "アプリが動きません。sudo journalctl -u asagiri -n 50 で理由を見てください（最後の返事: ${body:-なし}）" >&2
  return 1
}
