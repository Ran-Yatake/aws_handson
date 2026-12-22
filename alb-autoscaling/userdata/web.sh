#!/bin/bash
# =====================================================================
# ひかり台フェス チケット案内サイト（学習用）の起動スクリプト（ユーザーデータ）
#  - Apache (httpd) を入れて、トップページ・ヘルスチェック用のページを作る
#  - ページに「どの AZ の・どのインスタンスが返したか」を表示する（負荷分散が目で見える）
#  - 8080 番ポートに「/info/」用の別サイトを作る（06 章のパスベースルーティング用）
# コンソール（03 章）でも CDK（07 章）でも、このファイルをそのまま使います。
# =====================================================================
set -euxo pipefail

dnf install -y httpd

# --- インスタンスメタデータを IMDSv2（トークン必須）で読む ---
TOKEN=$(curl -sS -X PUT "http://169.254.169.254/latest/api/token" \
  -H "X-aws-ec2-metadata-token-ttl-seconds: 300")
md() {
  curl -sS -H "X-aws-ec2-metadata-token: ${TOKEN}" \
    "http://169.254.169.254/latest/meta-data/$1"
}
INSTANCE_ID=$(md instance-id)
AZ=$(md placement/availability-zone)
PRIVATE_IP=$(md local-ipv4)
INSTANCE_TYPE=$(md instance-type)
STARTED_AT=$(TZ=Asia/Tokyo date '+%Y-%m-%d %H:%M:%S')

# AZ ごとに色を変える（どちらの AZ が返したか、ひと目でわかるように）
case "${AZ}" in
  *a) COLOR="#2563EB" ;;   # 青
  *c) COLOR="#EA580C" ;;   # オレンジ
  *d) COLOR="#059669" ;;   # 緑
  *)  COLOR="#6B7280" ;;   # 灰色
esac

# --- Apache の設定：キャッシュさせない + 8080 番に /info/ 用のサイト ---
cat > /etc/httpd/conf.d/hikari.conf <<'CONF'
# ブラウザにキャッシュさせない（更新のたびに、どのサーバーが返したかを確かめたいので）
Header always set Cache-Control "no-store"

# 06 章（任意）のパスベースルーティング用：8080 番ポートで /info/ だけを返す別サイト
Listen 8080
<VirtualHost *:8080>
  DocumentRoot /var/www/info-site
</VirtualHost>
CONF

# --- トップページ（80 番） ---
cat > /var/www/html/index.html <<HTML
<!DOCTYPE html>
<html lang="ja">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="served-by" content="${INSTANCE_ID} ${AZ}">
  <title>ひかり台フェス 2027 チケット案内</title>
  <style>
    body { font-family: "Hiragino Sans", "Yu Gothic", Meiryo, sans-serif; margin: 0; background: #FFF7ED; color: #1F2937; }
    header { background: #F59E0B; color: #FFFFFF; padding: 28px 20px; text-align: center; }
    header h1 { margin: 0; font-size: 30px; }
    header p { margin: 8px 0 0; }
    main { max-width: 760px; margin: 24px auto; padding: 0 16px; }
    .card { background: #FFFFFF; border-radius: 12px; padding: 18px 22px; margin-bottom: 18px; box-shadow: 0 1px 4px rgba(0,0,0,.08); }
    table { border-collapse: collapse; width: 100%; }
    td, th { border-bottom: 1px solid #E5E7EB; padding: 8px; text-align: left; }
    .server { border: 4px solid ${COLOR}; }
    .server h2 { color: ${COLOR}; margin-top: 0; }
    .big { font-size: 22px; font-weight: bold; color: ${COLOR}; }
    footer { text-align: center; font-size: 12px; color: #6B7280; padding: 20px; }
  </style>
</head>
<body>
  <header>
    <h1>ひかり台フェス 2027</h1>
    <p>8 月 21 日（土）・22 日（日）　ひかり台中央公園（架空のイベントです）</p>
  </header>
  <main>
    <div class="card">
      <h2>チケットのご案内</h2>
      <table>
        <tr><th>種類</th><th>料金</th><th>発売日</th></tr>
        <tr><td>1 日券</td><td>1,500 円</td><td>7 月 1 日 10:00〜</td></tr>
        <tr><td>2 日通し券</td><td>2,500 円</td><td>7 月 1 日 10:00〜</td></tr>
        <tr><td>中学生以下</td><td>無料（要整理券）</td><td>当日配布</td></tr>
      </table>
      <p>※ 発売日の 10:00 は大変混み合います。ページが表示されない場合は、少し待ってから更新してください。</p>
    </div>
    <div class="card server">
      <h2>このページを返したサーバー</h2>
      <p class="big">${AZ}</p>
      <table>
        <tr><th>インスタンス ID</th><td>${INSTANCE_ID}</td></tr>
        <tr><th>アベイラビリティーゾーン</th><td>${AZ}</td></tr>
        <tr><th>プライベート IP</th><td>${PRIVATE_IP}</td></tr>
        <tr><th>インスタンスタイプ</th><td>${INSTANCE_TYPE}</td></tr>
        <tr><th>起動した時刻（日本時間）</th><td>${STARTED_AT}</td></tr>
      </table>
      <p>ブラウザで何度か更新（F5）してみましょう。AZ やインスタンス ID が変われば、負荷分散されています。</p>
    </div>
  </main>
  <footer>ひかり台フェス実行委員会（架空）／ AWS ハンズオン教材の練習用ページです</footer>
</body>
</html>
HTML

# --- ヘルスチェック用のページ（ALB が定期的に見に来る） ---
echo "ok" > /var/www/html/health.html

# --- 8080 番の /info/ 用のサイト ---
mkdir -p /var/www/info-site/info
cat > /var/www/info-site/info/index.html <<HTML
<!DOCTYPE html>
<html lang="ja">
<head><meta charset="UTF-8"><meta name="served-by" content="${INSTANCE_ID} ${AZ}"><title>サーバー情報（info）</title></head>
<body style="font-family: sans-serif; background: #F0FDFA;">
  <h1>サーバー情報ページ（/info/）</h1>
  <p>このページは <b>8080 番ポート</b> の別サイトです。ALB の <b>パスベースルーティング</b> で、<code>/info/</code> だけがここに届きます。</p>
  <ul>
    <li>インスタンス ID：${INSTANCE_ID}</li>
    <li>AZ：${AZ}</li>
    <li>起動した時刻（日本時間）：${STARTED_AT}</li>
  </ul>
</body>
</html>
HTML
echo "ok" > /var/www/info-site/info/health.html

systemctl enable --now httpd
