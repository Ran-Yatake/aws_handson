#!/bin/bash
# ============================================================
# こむぎ堂 Web サイト：EC2 の user data（初回の起動のときに 1 回だけ、root で実行される）
#   - Apache（httpd）を入れて起動し、自動起動を有効にする
#   - お店紹介のページ（index.html）を書き出す
#   - ページの下に「このページを返したサーバー」の情報を入れる（IMDSv2 で取得）
# 実行の記録は /var/log/cloud-init-output.log に残る
# ============================================================
set -euxo pipefail

# 1) Apache をインストールして、起動 + 自動起動を有効にする
dnf install -y httpd
systemctl enable --now httpd

# 2) インスタンスメタデータ（IMDSv2）から、インスタンス ID と AZ を読む
#    まずトークンを PUT で受け取り、そのトークンを付けて GET する（IMDSv2 のルール）
TOKEN=$(curl -sS -X PUT "http://169.254.169.254/latest/api/token" \
  -H "X-aws-ec2-metadata-token-ttl-seconds: 300")
INSTANCE_ID=$(curl -sS -H "X-aws-ec2-metadata-token: ${TOKEN}" \
  http://169.254.169.254/latest/meta-data/instance-id)
AZ=$(curl -sS -H "X-aws-ec2-metadata-token: ${TOKEN}" \
  http://169.254.169.254/latest/meta-data/placement/availability-zone)
BUILT_AT=$(TZ=Asia/Tokyo date '+%Y-%m-%d %H:%M')

# 3) お店紹介のページを書き出す（'EOF' と引用符で囲むと、中の $ は変数として展開されない）
cat > /var/www/html/index.html <<'EOF'
<!DOCTYPE html>
<html lang="ja">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>町のパン屋 こむぎ堂</title>
  <style>
    body { margin: 0; font-family: "Hiragino Sans", "Noto Sans JP", "Yu Gothic", Meiryo, sans-serif; color: #3f2d1c; background: #fffaf0; line-height: 1.7; }
    header { background: #c8853a; color: #fff; text-align: center; padding: 40px 16px 32px; }
    header h1 { margin: 0; font-size: 2.2em; letter-spacing: 0.1em; }
    header p { margin: 8px 0 0; }
    main { max-width: 760px; margin: 0 auto; padding: 16px; }
    h2 { border-left: 8px solid #c8853a; padding-left: 10px; font-size: 1.3em; }
    .news { background: #fff3d6; border-radius: 10px; padding: 12px 16px; }
    .menu { display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 12px; }
    .item { background: #fff; border: 2px solid #f0d9b5; border-radius: 12px; padding: 12px; text-align: center; }
    .item .name { font-weight: bold; font-size: 1.1em; }
    .item .price { color: #b4561c; }
    table { border-collapse: collapse; }
    td { padding: 4px 12px 4px 0; }
    footer { margin-top: 32px; background: #3f2d1c; color: #f5e6cc; font-size: 0.85em; padding: 16px; text-align: center; }
    footer code { color: #ffd98a; }
  </style>
</head>
<body>
  <header>
    <h1>こむぎ堂</h1>
    <p>みどり町の小さなパン屋です。毎朝 6 時から焼いています。</p>
  </header>
  <main>
    <h2>お知らせ</h2>
    <div class="news">
      <p>今月の新作は「はちみつレモンのデニッシュ」です。数量限定なので、お早めにどうぞ。</p>
      <p>毎週水曜日は定休日です。</p>
    </div>

    <h2>人気のパン</h2>
    <div class="menu">
      <div class="item"><div class="name">こむぎ食パン</div><div>もっちり、ほんのり甘い</div><div class="price">1 斤 380 円</div></div>
      <div class="item"><div class="name">メロンパン</div><div>外はサクサク</div><div class="price">180 円</div></div>
      <div class="item"><div class="name">クロワッサン</div><div>バターたっぷり</div><div class="price">220 円</div></div>
      <div class="item"><div class="name">つぶあんパン</div><div>北の大地の小豆</div><div class="price">160 円</div></div>
    </div>

    <h2>営業時間とアクセス</h2>
    <table>
      <tr><td>営業時間</td><td>7:00〜18:00（売り切れしだい終了）</td></tr>
      <tr><td>定休日</td><td>水曜日</td></tr>
      <tr><td>場所</td><td>みどり町 3 丁目 こむぎ通り沿い（架空の町です）</td></tr>
    </table>
  </main>
  <footer>
    <p>&copy; こむぎ堂（この Web サイトは AWS の学習用の架空のお店です）</p>
    <p>このページを返したサーバー：<code>__INSTANCE_ID__</code>（<code>__AZ__</code>）／ ページを作った日時：__BUILT_AT__</p>
  </footer>
</body>
</html>
EOF

# 4) ページの中の目印（__INSTANCE_ID__ など）を、実際の値に置き換える
sed -i \
  -e "s/__INSTANCE_ID__/${INSTANCE_ID}/" \
  -e "s/__AZ__/${AZ}/" \
  -e "s/__BUILT_AT__/${BUILT_AT}/" \
  /var/www/html/index.html

echo "komugido: user data finished on ${INSTANCE_ID} (${AZ})"
