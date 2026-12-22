#!/bin/bash
# ============================================================
# ゆのか温泉ナビ：EC2 の user data（初回の起動のときに 1 回だけ、root で実行される）
#   - Apache（httpd）を入れて起動し、自動起動を有効にする
#   - アクセスログを「JSON 形式」で書くように設定する（Logs Insights で調べやすくするため）
#   - 観光案内のページ（index.html）と、学習用の「混雑状況 API」（CGI）を作る
#   - 負荷をかける学習用コマンド（/usr/local/bin/yunoka-load）を置く
# 実行の記録は /var/log/cloud-init-output.log に残る
# ※ CloudWatch エージェントは、ここでは入れない（04 章で Run Command を使って入れる）
# ============================================================
set -euxo pipefail

# 1) Apache をインストールする
dnf install -y httpd

# 2) アクセスログを JSON 形式にする
#    duration_ms は「リクエストの処理にかかった時間（ミリ秒）」。遅いリクエストを探すのに使う
cat > /etc/httpd/conf.d/yunoka-log.conf <<'EOF'
LogFormat "{\"time\":\"%{%Y-%m-%dT%H:%M:%S%z}t\",\"ip\":\"%a\",\"method\":\"%m\",\"path\":\"%U\",\"query\":\"%q\",\"status\":%>s,\"bytes\":%B,\"duration_ms\":%{ms}T,\"ua\":\"%{User-Agent}i\"}" yunoka_json
CustomLog "logs/access_log" yunoka_json
EOF
#    もとの設定（combined 形式）の CustomLog は、二重に書かれないようにコメントにする
sed -i 's|^\(\s*CustomLog "logs/access_log" combined\)|#\1|' /etc/httpd/conf/httpd.conf
apachectl configtest

# 3) 学習用の「混雑状況 API」（CGI）を作る
#    /cgi-bin/konzatsu           … 混雑状況を JSON で返す（200）
#    /cgi-bin/konzatsu?slow=3    … 3 秒待ってから返す（遅いリクエストの練習。0〜9 秒）
#    /cgi-bin/konzatsu?fail=1    … わざと 500 エラーを返す（5xx の練習）
cat > /var/www/cgi-bin/konzatsu <<'EOF'
#!/bin/bash
q="${QUERY_STRING:-}"
slow=$(echo "$q" | sed -n 's/.*slow=\([0-9]\).*/\1/p')
if [ -n "$slow" ]; then sleep "$slow"; fi
if echo "$q" | grep -q 'fail=1'; then
  # 標準エラーに書いた内容は、Apache のエラーログ（error_log）に残る
  echo "yunoka: konzatsu backend timeout (simulated for training)" >&2
  echo "Status: 500 Internal Server Error"
  echo "Content-Type: application/json; charset=UTF-8"
  echo ""
  echo '{"error":"混雑状況を取得できませんでした（学習用のわざとのエラーです）"}'
  exit 0
fi
echo "Content-Type: application/json; charset=UTF-8"
echo ""
echo "{\"updated\":\"$(TZ=Asia/Tokyo date '+%H:%M')\",\"baths\":[{\"name\":\"しらさぎの湯\",\"level\":\"すいている\"},{\"name\":\"もみじの湯\",\"level\":\"ふつう\"},{\"name\":\"ほたるの足湯\",\"level\":\"こんでいる\"}]}"
EOF
chmod 755 /var/www/cgi-bin/konzatsu

# 4) インスタンスメタデータ（IMDSv2）から、インスタンス ID と AZ を読む
TOKEN=$(curl -sS -X PUT "http://169.254.169.254/latest/api/token" \
  -H "X-aws-ec2-metadata-token-ttl-seconds: 300")
INSTANCE_ID=$(curl -sS -H "X-aws-ec2-metadata-token: ${TOKEN}" \
  http://169.254.169.254/latest/meta-data/instance-id)
AZ=$(curl -sS -H "X-aws-ec2-metadata-token: ${TOKEN}" \
  http://169.254.169.254/latest/meta-data/placement/availability-zone)

# 5) 観光案内のページを書き出す（'EOF' と引用符で囲むと、中の $ は展開されない）
cat > /var/www/html/index.html <<'EOF'
<!DOCTYPE html>
<html lang="ja">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>ゆのか温泉ナビ</title>
  <style>
    body { margin: 0; font-family: "Hiragino Sans", "Noto Sans JP", "Yu Gothic", Meiryo, sans-serif; color: #2b2b3a; background: #f7f4ee; line-height: 1.7; }
    header { background: linear-gradient(135deg, #3b5b7a, #6b8fb0); color: #fff; text-align: center; padding: 40px 16px 32px; }
    header h1 { margin: 0; font-size: 2.2em; letter-spacing: 0.1em; }
    main { max-width: 760px; margin: 0 auto; padding: 16px; }
    h2 { border-left: 8px solid #3b5b7a; padding-left: 10px; font-size: 1.3em; }
    .spots { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 12px; }
    .spot { background: #fff; border: 2px solid #d9e2ec; border-radius: 12px; padding: 12px; }
    .spot .name { font-weight: bold; font-size: 1.1em; }
    #konzatsu { background: #fff; border-radius: 10px; padding: 12px 16px; }
    footer { margin-top: 32px; background: #2b2b3a; color: #e6e6f0; font-size: 0.85em; padding: 16px; text-align: center; }
    footer code { color: #ffd98a; }
  </style>
</head>
<body>
  <header>
    <h1>ゆのか温泉ナビ</h1>
    <p>山あいの町・ゆのか町の観光案内です。湯けむりの中で、ゆっくりしていってください。</p>
  </header>
  <main>
    <h2>いまの混雑状況</h2>
    <div id="konzatsu">読み込み中…</div>

    <h2>おすすめスポット</h2>
    <div class="spots">
      <div class="spot"><div class="name">しらさぎの湯</div><div>町でいちばん古い共同浴場。朝 6 時から。</div></div>
      <div class="spot"><div class="name">もみじの湯</div><div>秋は露天風呂から紅葉が見えます。</div></div>
      <div class="spot"><div class="name">ほたるの足湯</div><div>川沿いの無料の足湯。夏の夜はほたるも。</div></div>
      <div class="spot"><div class="name">湯けむり横丁</div><div>温泉まんじゅうと射的のお店が並びます。</div></div>
    </div>
  </main>
  <footer>
    <p>&copy; ゆのか町観光協会（この Web サイトは AWS の学習用の架空の町です）</p>
    <p>このページを返したサーバー：<code>__INSTANCE_ID__</code>（<code>__AZ__</code>）</p>
  </footer>
  <script>
    fetch('/cgi-bin/konzatsu')
      .then(function (r) { return r.json(); })
      .then(function (d) {
        var html = d.baths.map(function (b) { return b.name + '：<b>' + b.level + '</b>'; }).join('<br>');
        document.getElementById('konzatsu').innerHTML = html + '<br><small>更新 ' + d.updated + '</small>';
      })
      .catch(function () { document.getElementById('konzatsu').textContent = '混雑状況を取得できませんでした'; });
  </script>
</body>
</html>
EOF

# 6) ページの中の目印を、実際の値に置き換える
sed -i -e "s/__INSTANCE_ID__/${INSTANCE_ID}/" -e "s/__AZ__/${AZ}/" /var/www/html/index.html

# 7) 負荷をかける学習用コマンド（yunoka-load）を置く。中身は tools/server-load.sh と同じ
cat > /usr/local/bin/yunoka-load <<'LOADEOF'
#!/bin/bash
# ============================================================
# サーバーの中で負荷をかける学習用スクリプト（Session Manager で接続して実行する）
#   user data で /usr/local/bin/yunoka-load として入る。使い方:
#     yunoka-load cpu 5       # CPU を 5 分間 100% 近くにする（最大 15 分）
#     yunoka-load mem 3       # メモリを約 400 MiB、3 分間使う（最大 15 分）
#     yunoka-load disk        # 2 GiB のファイルを作り、ディスク使用率を上げる
#     yunoka-load clean       # disk で作ったファイルを消す
#   ※ 決められた時間がたつと自動で止まる。すぐ止めたいときは Ctrl+C
# ============================================================
set -eu

mode="${1:-}"
minutes="${2:-5}"
# 管理者の権限（sudo）は不要。数字以外・大きすぎる値は使わない（止め忘れ防止）
case "$minutes" in ''|*[!0-9]*) minutes=5 ;; esac
if [ "$minutes" -gt 15 ]; then minutes=15; fi
if [ "$minutes" -lt 1 ]; then minutes=1; fi
seconds=$((minutes * 60))
bigfile=/var/tmp/yunoka-bigfile

case "$mode" in
  cpu)
    cores=$(nproc)
    echo "CPU に ${minutes} 分間、負荷をかけます（${cores} コア分）"
    for _ in $(seq "$cores"); do
      timeout "$seconds" sh -c 'while :; do :; done' &
    done
    wait || true
    echo "CPU の負荷を止めました"
    ;;
  mem)
    echo "メモリを約 400 MiB、${minutes} 分間使います"
    # python3 は Amazon Linux 2023 に最初から入っている
    python3 -c "import time; b = bytearray(400 * 1024 * 1024); time.sleep(${seconds})"
    echo "メモリを解放しました"
    ;;
  disk)
    echo "${bigfile} に 2 GiB のファイルを作ります（終わったら clean で消してください）"
    fallocate -l 2G "$bigfile"
    df -h /
    ;;
  clean)
    rm -f "$bigfile"
    echo "${bigfile} を消しました"
    df -h /
    ;;
  *)
    echo "使い方: yunoka-load {cpu|mem|disk|clean} [分]" >&2
    exit 1
    ;;
esac
LOADEOF
chmod 755 /usr/local/bin/yunoka-load

# 8) Apache を起動し、自動起動を有効にする
systemctl enable --now httpd

echo "yunoka: user data finished on ${INSTANCE_ID} (${AZ})"
