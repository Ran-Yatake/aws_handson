#!/bin/bash
# みどり野図書館 職員用ページ（社内用サーバー）の user data
# - プライベートサブネットの EC2 で 1 回だけ実行される（起動時）
# - インターネットに出られないので、何もインストールしない
#   （Amazon Linux 2023 に最初から入っている python3 の http.server を使う）
# - 8080 番ポートで、職員用のお知らせページを返す
set -euxo pipefail

mkdir -p /opt/staff
cat > /opt/staff/index.html <<'HTML'
<!DOCTYPE html>
<html lang="ja">
<head><meta charset="UTF-8"><title>みどり野図書館 職員用ページ</title></head>
<body style="font-family: sans-serif; background: #EFF6FF;">
  <h1>みどり野図書館 職員用ページ（社内用）</h1>
  <p>このページは、VPC の中（プライベートサブネット）からだけ見られます。</p>
  <ul>
    <li>今週の返却期限切れ：12 冊（練習用の架空のデータ）</li>
    <li>移動図書館の巡回：火曜・金曜</li>
    <li>蔵書点検：来月の第 2 月曜（休館日）</li>
  </ul>
</body>
</html>
HTML

# systemd のサービスにして、再起動しても自動で動くようにする
cat > /etc/systemd/system/staff-page.service <<'UNIT'
[Unit]
Description=Midorino library staff page (python http.server on 8080)
After=network-online.target

[Service]
ExecStart=/usr/bin/python3 -m http.server 8080 --directory /opt/staff
Restart=always
User=nobody

[Install]
WantedBy=multi-user.target
UNIT

systemctl daemon-reload
systemctl enable --now staff-page.service
