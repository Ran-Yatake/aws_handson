#!/bin/bash
# みどり野図書館 蔵書検索（公開用 Web サーバー）の user data
# - パブリックサブネットの EC2 で 1 回だけ実行される（起動時）
# - Apache (httpd) を入れて、蔵書検索のページを置く
# - IMDSv2（トークンが必要な方式）で、自分の AZ とプライベート IP を調べてページに表示する
set -euxo pipefail

dnf -y install httpd

# IMDSv2：先にトークンをもらい、そのトークンを付けてメタデータを読む
TOKEN=$(curl -sS -X PUT "http://169.254.169.254/latest/api/token" -H "X-aws-ec2-metadata-token-ttl-seconds: 300")
AZ=$(curl -sS -H "X-aws-ec2-metadata-token: $TOKEN" http://169.254.169.254/latest/meta-data/placement/availability-zone)
PRIVATE_IP=$(curl -sS -H "X-aws-ec2-metadata-token: $TOKEN" http://169.254.169.254/latest/meta-data/local-ipv4)

cat > /var/www/html/index.html <<'HTML'
<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>みどり野図書館 蔵書検索</title>
<style>
  body { font-family: "Hiragino Sans", "Noto Sans JP", "Yu Gothic", Meiryo, sans-serif; margin: 0; background: #F0FDF4; color: #1F2937; }
  header { background: #15803D; color: #FFFFFF; padding: 20px 24px; }
  header h1 { margin: 0; font-size: 24px; }
  header p { margin: 6px 0 0; font-size: 14px; }
  main { max-width: 760px; margin: 24px auto; padding: 0 16px; }
  input { width: 100%; box-sizing: border-box; font-size: 18px; padding: 10px; border: 2px solid #15803D; border-radius: 8px; }
  table { width: 100%; border-collapse: collapse; margin-top: 16px; background: #FFFFFF; }
  th, td { border-bottom: 1px solid #D1D5DB; padding: 8px; text-align: left; font-size: 15px; }
  th { background: #DCFCE7; }
  .ok { color: #15803D; font-weight: bold; }
  .ng { color: #B91C1C; }
  footer { max-width: 760px; margin: 24px auto; padding: 0 16px 24px; font-size: 13px; color: #4B5563; }
  code { background: #E5E7EB; padding: 2px 6px; border-radius: 4px; }
</style>
</head>
<body>
<header>
  <h1>みどり野図書館 蔵書検索</h1>
  <p>書名・著者名で検索できます（練習用の架空の蔵書です）</p>
</header>
<main>
  <input id="q" type="search" placeholder="例：星、ふくろう、料理" autofocus>
  <table>
    <thead><tr><th>書名</th><th>著者</th><th>棚</th><th>状態</th></tr></thead>
    <tbody id="list"></tbody>
  </table>
</main>
<footer>
  このページを返したサーバー：AZ <code>__AZ__</code> ／ プライベート IP <code>__PRIVATE_IP__</code>
</footer>
<script>
  // 架空の蔵書データ（実在の本ではありません）
  const books = [
    ["星をかぞえる夜のふくろう", "森野 しずく", "児童 A-3", true],
    ["はじめての家庭菜園", "畑中 みのる", "生活 C-1", false],
    ["みどり野町の 100 年", "みどり野町史編さん会", "郷土 L-2", true],
    ["ことばの森を歩く", "言葉井 ふみ", "文学 B-7", true],
    ["おいしい季節の料理帖", "台所 ゆず", "生活 C-4", true],
    ["川べりの小さな博物誌", "水辺 あおい", "自然 D-2", false],
    ["ネットワークのしくみ図鑑", "通信 ひかり", "技術 T-1", true],
    ["星座と神話のものがたり", "夜空 すばる", "自然 D-5", true]
  ];
  const list = document.getElementById("list");
  function render(word) {
    list.innerHTML = "";
    books
      .filter(b => !word || b[0].includes(word) || b[1].includes(word))
      .forEach(b => {
        const tr = document.createElement("tr");
        [b[0], b[1], b[2]].forEach(v => { const td = document.createElement("td"); td.textContent = v; tr.appendChild(td); });
        const st = document.createElement("td");
        st.textContent = b[3] ? "貸出可" : "貸出中";
        st.className = b[3] ? "ok" : "ng";
        tr.appendChild(st);
        list.appendChild(tr);
      });
  }
  document.getElementById("q").addEventListener("input", e => render(e.target.value.trim()));
  render("");
</script>
</body>
</html>
HTML

sed -i "s/__AZ__/${AZ}/; s/__PRIVATE_IP__/${PRIVATE_IP}/" /var/www/html/index.html

systemctl enable --now httpd
