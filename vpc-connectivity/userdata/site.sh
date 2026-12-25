#!/bin/bash
# あかつき物産 確認用サーバーの user data（すべての拠点で同じファイルを使う）
# - 最初の起動のときに 1 回だけ実行される
# - 何もインストールしない（Amazon Linux 2023 に最初から入っている python3 と curl を使う）
# - 自分のプライベート IP の先頭から、どの拠点かを判断する
# - 8080 番：拠点のページ（共有サービスには在庫照会 /stock.json もある）
# - 9090 番：管理画面（共有サービスだけ）
set -euxo pipefail

IP=$(hostname -I | awk '{print $1}')
case "$IP" in
  10.10.*) SITE="本社 (hq)" ;;
  10.20.*) SITE="店舗 1 号店 (store)" ;;
  10.21.*) SITE="店舗 2 号店 (store2)" ;;
  10.30.*) SITE="共有サービス (shared)" ;;
  *)       SITE="不明な拠点" ;;
esac

# ---- 8080 番のページ ----
mkdir -p /opt/akatsuki/web
echo "こちらは ${SITE} です。IP: ${IP}" > /opt/akatsuki/web/index.html

cat > /etc/systemd/system/akatsuki-web.service <<'UNIT'
[Unit]
Description=Akatsuki Bussan test page (python http.server on 8080)
After=network-online.target

[Service]
ExecStart=/usr/bin/python3 -m http.server 8080 --directory /opt/akatsuki/web
Restart=always
User=nobody

[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable --now akatsuki-web

# ---- 共有サービスだけ：在庫照会と管理画面 ----
if [[ "$IP" == 10.30.* ]]; then
  cat > /opt/akatsuki/web/stock.json <<'JSON'
{"service": "在庫照会", "items": [{"code": "AK-101", "name": "あかつき煎餅", "stock": 120}, {"code": "AK-205", "name": "朝焼け茶", "stock": 45}]}
JSON
  mkdir -p /opt/akatsuki/admin
  echo "共有サービスの管理画面です（本社の担当者だけが使います）" > /opt/akatsuki/admin/index.html
  sed -e 's/8080/9090/g' -e 's#/opt/akatsuki/web#/opt/akatsuki/admin#' -e 's/test page/admin page/' \
    /etc/systemd/system/akatsuki-web.service > /etc/systemd/system/akatsuki-admin.service
  systemctl daemon-reload
  systemctl enable --now akatsuki-admin
fi

# ---- 疎通確認コマンド reach：4 つの拠点に 3 秒ずつ HTTP で話しかける ----
cat > /usr/local/bin/reach <<'REACH'
#!/bin/bash
echo "--- $(hostname -I | awk '{print $1}') から ---"
for target in 10.10.0.10:本社 10.20.0.10:店舗1号店 10.21.0.10:店舗2号店 10.30.0.10:共有サービス; do
  ip="${target%%:*}"; name="${target#*:}"
  if curl -s -m 3 -o /dev/null "http://${ip}:8080/"; then
    echo "OK  ${ip}  ${name}"
  else
    echo "NG  ${ip}  ${name}"
  fi
done
REACH
chmod 755 /usr/local/bin/reach
