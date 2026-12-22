#!/bin/bash
# ほしぞら珈琲 予約アプリの user data（初回起動時に root で 1 回だけ実行）
# ★ 次の 2 行を自分の RDS の値に書き換える（05 章）★
DB_HOST="__DB_HOST__"
DB_SECRET_ARN="__DB_SECRET_ARN__"
DB_NAME="hoshizora"
APP_REGION="ap-northeast-1"
set -euxo pipefail
exec > >(tee -a /var/log/hoshizora-setup.log) 2>&1

if [[ "$DB_HOST" == __* || "$DB_SECRET_ARN" == __* ]]; then
  echo "ERROR: DB_HOST / DB_SECRET_ARN が未設定です"
  exit 1
fi

# 1) OS のパッケージ（Amazon Linux のリポジトリ）
dnf install -y python3.12 python3.12-pip

# 2) アプリ用のユーザーとフォルダ
id hoshizora >/dev/null 2>&1 || useradd --system --home-dir /opt/hoshizora --shell /sbin/nologin hoshizora
mkdir -p /opt/hoshizora /etc/hoshizora

# 3) Python のパッケージ（PyPI＝インターネット）
python3.12 -m venv /opt/hoshizora/venv
/opt/hoshizora/venv/bin/pip install --quiet --upgrade pip
/opt/hoshizora/venv/bin/pip install --quiet "flask>=3.0,<4" "gunicorn>=23,<25" "pymysql>=1.1,<2" "boto3>=1.40"

# 4) RDS の CA 証明書（TLS 接続で相手を確かめる）
curl -fsSL -o /opt/hoshizora/global-bundle.pem https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem

# 5) 設定ファイル（パスワードは書かない）
cat > /etc/hoshizora/app.env <<EOF
DB_HOST=${DB_HOST}
DB_NAME=${DB_NAME}
DB_SECRET_ARN=${DB_SECRET_ARN}
APP_REGION=${APP_REGION}
AWS_DEFAULT_REGION=${APP_REGION}
EOF
chmod 644 /etc/hoshizora/app.env

# 6) アプリ本体（app/app.py）
cat > /opt/hoshizora/app.py <<'PYEOF'
"""ほしぞら珈琲 予約受付アプリ（学習用）。接続先は環境変数、パスワードは Secrets Manager から取る"""
import datetime
import json
import os
import socket
import time

import boto3
import pymysql
from flask import Flask, redirect, render_template_string, request, url_for

DB_HOST = os.environ.get("DB_HOST", "")
DB_NAME = os.environ.get("DB_NAME", "hoshizora")
DB_SECRET_ARN = os.environ.get("DB_SECRET_ARN", "")
APP_REGION = os.environ.get("APP_REGION", "ap-northeast-1")
CA_BUNDLE = os.environ.get("DB_CA_BUNDLE", "/opt/hoshizora/global-bundle.pem")
SECRET_CACHE_SECONDS = 300  # シークレットは 5 分だけ覚えておく（ローテーションに追従するため）

TIMES = [f"{h:02d}:{m:02d}" for h in range(10, 19) for m in (0, 30)][:-1]  # 10:00〜18:00
MAX_DAYS_AHEAD = 60

app = Flask(__name__)
_secret_cache = {"value": None, "expires": 0.0}
_schema_ready = False


# ---------- DB への接続 ----------

def get_credentials(force_refresh=False):
    """Secrets Manager から {username, password} を取る（キャッシュ付き）"""
    now = time.time()
    if not force_refresh and _secret_cache["value"] and now < _secret_cache["expires"]:
        return _secret_cache["value"]
    client = boto3.client("secretsmanager", region_name=APP_REGION)
    secret = json.loads(client.get_secret_value(SecretId=DB_SECRET_ARN)["SecretString"])
    _secret_cache["value"] = secret
    _secret_cache["expires"] = now + SECRET_CACHE_SECONDS
    return secret


def _open(secret, host):
    tls = {"ssl_ca": CA_BUNDLE, "ssl_verify_identity": True} if os.path.exists(CA_BUNDLE) else {}
    return pymysql.connect(
        host=host,
        user=secret["username"],
        password=secret["password"],
        database=DB_NAME,
        charset="utf8mb4",
        connect_timeout=5,
        cursorclass=pymysql.cursors.DictCursor,
        autocommit=True,
        **tls,  # TLS で接続し、サーバー証明書とホスト名を確かめる
    )


def connect(host=None):
    """DB に接続する。パスワードが変わっていたら（ローテーション）、シークレットを取り直して 1 回だけやり直す"""
    host = host or DB_HOST
    try:
        return _open(get_credentials(), host)
    except pymysql.err.OperationalError as e:
        if e.args and e.args[0] == 1045:  # Access denied
            return _open(get_credentials(force_refresh=True), host)
        raise


def ensure_schema():
    global _schema_ready
    if _schema_ready:
        return
    with connect() as conn, conn.cursor() as cur:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS reservations (
              id          INT AUTO_INCREMENT PRIMARY KEY,
              guest_name  VARCHAR(50)  NOT NULL,
              visit_date  DATE         NOT NULL,
              visit_time  TIME         NOT NULL,
              party_size  TINYINT      NOT NULL,
              note        VARCHAR(200) NOT NULL DEFAULT '',
              created_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP
            ) DEFAULT CHARSET = utf8mb4
            """
        )
    _schema_ready = True


# ---------- 入力のチェック ----------

def validate(form):
    errors = []
    name = form.get("guest_name", "").strip()
    note = form.get("note", "").strip()
    if not 1 <= len(name) <= 50:
        errors.append("お名前は 1〜50 文字で入力してください。")
    if len(note) > 200:
        errors.append("ご要望は 200 文字以内で入力してください。")
    try:
        visit_date = datetime.date.fromisoformat(form.get("visit_date", ""))
        today = datetime.date.today()
        if not today <= visit_date <= today + datetime.timedelta(days=MAX_DAYS_AHEAD):
            errors.append(f"日付は今日から {MAX_DAYS_AHEAD} 日先までを選んでください。")
    except ValueError:
        visit_date = None
        errors.append("日付を選んでください。")
    visit_time = form.get("visit_time", "")
    if visit_time not in TIMES:
        errors.append("時間を選んでください。")
    try:
        party_size = int(form.get("party_size", "0"))
        if not 1 <= party_size <= 6:
            raise ValueError
    except ValueError:
        party_size = 0
        errors.append("人数は 1〜6 名で選んでください。")
    return errors, (name, visit_date, visit_time, party_size, note)


# ---------- 画面 ----------

PAGE = """<!doctype html>
<html lang="ja"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ほしぞら珈琲 ご予約</title>
<style>
 body{font-family:sans-serif;margin:0;background:#FBF7F0;color:#3B2F2F}
 header{background:#2B2A4C;color:#FFF;padding:16px 24px} header p{margin:0;color:#F5D98B}
 main{max-width:760px;margin:20px auto;padding:0 16px} .card{background:#FFF;border-radius:12px;padding:16px;margin-bottom:16px}
 label{display:block;margin:8px 0 4px;font-weight:bold} input,select,textarea{width:100%;padding:8px;box-sizing:border-box}
 button{margin-top:12px;background:#8B5E3C;color:#FFF;border:0;border-radius:6px;padding:10px 20px}
 .ok{background:#E3F4E8;padding:10px} .ng{background:#FDECEC;padding:10px}
 table{width:100%;border-collapse:collapse} th,td{border-bottom:1px solid #EEE;padding:6px;text-align:left}
 footer{font-size:12px;color:#7A6F66;text-align:center}
</style></head><body>
<header><h1>☕ ほしぞら珈琲 ご予約受付</h1><p>夜空の見える小さな喫茶店（架空のお店です）</p></header>
<main>
{% if message %}<p class="ok">{{ message }}</p>{% endif %}
{% for e in errors %}<p class="ng">{{ e }}</p>{% endfor %}
{% if db_error %}<p class="ng">データベースに接続できません：{{ db_error }}</p>{% endif %}
<div class="card"><h2>ご予約フォーム</h2>
<form method="post" action="{{ url_for('reserve') }}">
 <label>お名前（架空の名前で試してください）</label><input name="guest_name" maxlength="50" required>
 <label>日付</label><input type="date" name="visit_date" min="{{ today }}" required>
 <label>時間</label><select name="visit_time">{% for t in times %}<option>{{ t }}</option>{% endfor %}</select>
 <label>人数</label><select name="party_size">{% for n in range(1, 7) %}<option>{{ n }}</option>{% endfor %}</select>
 <label>ご要望（任意）</label><textarea name="note" maxlength="200" rows="2"></textarea>
 <button type="submit">予約する</button>
</form></div>
<div class="card"><h2>これからのご予約（スタッフ用の一覧）</h2>
{% if rows %}<table><tr><th>#</th><th>日付</th><th>時間</th><th>お名前</th><th>人数</th><th>ご要望</th></tr>
{% for r in rows %}<tr><td>{{ r.id }}</td><td>{{ r.visit_date }}</td><td>{{ r.visit_time_s }}</td><td>{{ r.guest_name }}</td><td>{{ r.party_size }}</td><td>{{ r.note }}</td></tr>{% endfor %}
</table>{% else %}<p>まだ予約はありません。</p>{% endif %}
</div>
<footer>Web サーバー: {{ server }} ／ 接続先 DB: {{ db_host }}</footer>
</main></body></html>"""


def render(message="", errors=(), status=200):
    rows, db_error = [], ""
    try:
        ensure_schema()
        with connect() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT id, guest_name, visit_date, visit_time, party_size, note FROM reservations"
                " WHERE visit_date >= CURDATE() ORDER BY visit_date, visit_time, id LIMIT 100"
            )
            rows = cur.fetchall()
        for r in rows:
            r["visit_time_s"] = str(r["visit_time"])[:-3]  # 10:00:00 → 10:00
    except Exception as e:  # 学習用：原因が画面でわかるように種類だけ出す
        db_error = type(e).__name__
        app.logger.exception("DB error")
        status = 500
    html = render_template_string(
        PAGE, message=message, errors=errors, db_error=db_error, rows=rows, times=TIMES,
        today=datetime.date.today().isoformat(), server=socket.gethostname(), db_host=DB_HOST.split(".")[0],
    )
    return html, status


@app.get("/")
def index():
    return render(message=request.args.get("msg", ""))


@app.post("/reserve")
def reserve():
    errors, values = validate(request.form)
    if errors:
        return render(errors=errors, status=400)
    ensure_schema()
    with connect() as conn, conn.cursor() as cur:
        cur.execute(
            "INSERT INTO reservations (guest_name, visit_date, visit_time, party_size, note)"
            " VALUES (%s, %s, %s, %s, %s)",  # プレースホルダーで SQL インジェクションを防ぐ
            values,
        )
        new_id = cur.lastrowid
    return redirect(url_for("index", msg=f"ご予約を受け付けました（予約番号 {new_id}）"))


@app.get("/health")
def health():
    try:
        ensure_schema()
        with connect() as conn, conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS n, @@time_zone AS tz FROM reservations")
            row = cur.fetchone()
        return {"status": "ok", "db_host": DB_HOST, "reservations": row["n"], "db_time_zone": row["tz"]}
    except Exception as e:
        return {"status": "ng", "db_host": DB_HOST, "error": type(e).__name__}, 500
PYEOF

# 7) SQL を打つツール（app/dbshell.py）
cat > /opt/hoshizora/dbshell.py <<'PYEOF'
"""ほしぞら珈琲の DB に SQL を打つツール（学習用）。EC2 の上で hoshizora-db として使う

  hoshizora-db [-e "SQL"] [--host エンドポイント] [--secret-arn ARN]
"""
import argparse
import os
import sys

ENV_FILE = "/etc/hoshizora/app.env"


def load_env(path):
    """KEY=VALUE 形式の設定ファイルを読み、環境変数にする"""
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip().strip('"'))


def print_rows(cur):
    if cur.description is None:
        print(f"OK（{cur.rowcount} 行に影響）")
        return
    cols = [d[0] for d in cur.description]
    rows = [[("NULL" if v is None else str(v)) for v in row.values()] for row in cur.fetchall()]
    widths = [max([len(c)] + [len(r[i]) for r in rows]) for i, c in enumerate(cols)]
    print(" | ".join(c.ljust(w) for c, w in zip(cols, widths)))
    print("-+-".join("-" * w for w in widths))
    for r in rows:
        print(" | ".join(v.ljust(w) for v, w in zip(r, widths)))
    print(f"({len(rows)} 行)")


def run(conn, sql):
    with conn.cursor() as cur:
        cur.execute(sql)
        print_rows(cur)


def main():
    parser = argparse.ArgumentParser(description="ほしぞら珈琲の DB に SQL を打つ")
    parser.add_argument("--host", help="接続先のエンドポイント（省略すると app.env の DB_HOST）")
    parser.add_argument("--secret-arn", help="シークレットの ARN（省略すると app.env の DB_SECRET_ARN）")
    parser.add_argument("-e", "--execute", help="この SQL を 1 回だけ実行して終わる")
    args = parser.parse_args()

    load_env(ENV_FILE)
    if args.secret_arn:
        os.environ["DB_SECRET_ARN"] = args.secret_arn
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import app as webapp  # アプリと同じ接続の部品を使う（環境変数を読んでから import する）

    host = args.host or webapp.DB_HOST
    conn = webapp.connect(host)
    print(f"接続しました: {host}（データベース {webapp.DB_NAME}）")
    try:
        if args.execute:
            run(conn, args.execute)
            return
        print("SQL を入力して Enter（最後の ; は省略可）。exit で終わります。")
        while True:
            try:
                sql = input("hoshizora> ").strip().rstrip(";")
            except EOFError:
                break
            if sql.lower() in ("exit", "quit"):
                break
            if not sql:
                continue
            try:
                run(conn, sql)
            except Exception as e:  # SQL の間違いではツールを終わらせない
                print(f"エラー: {e}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
PYEOF

# 8) コマンド hoshizora-db と hoshizora-switch-db
cat > /usr/local/bin/hoshizora-db <<'EOF'
#!/bin/bash
exec /opt/hoshizora/venv/bin/python /opt/hoshizora/dbshell.py "$@"
EOF
cat > /usr/local/bin/hoshizora-switch-db <<'EOF'
#!/bin/bash
set -euo pipefail
[[ $# -ge 1 ]] || { echo "usage: sudo hoshizora-switch-db ENDPOINT [SECRET_ARN]"; exit 1; }
cp /etc/hoshizora/app.env "/etc/hoshizora/app.env.bak.$(date +%Y%m%d%H%M%S)"
sed -i "s|^DB_HOST=.*|DB_HOST=$1|" /etc/hoshizora/app.env
if [[ $# -ge 2 ]]; then sed -i "s|^DB_SECRET_ARN=.*|DB_SECRET_ARN=$2|" /etc/hoshizora/app.env; fi
systemctl restart hoshizora
grep -E '^(DB_HOST|DB_SECRET_ARN)=' /etc/hoshizora/app.env
EOF
chmod 755 /usr/local/bin/hoshizora-db /usr/local/bin/hoshizora-switch-db
chown -R hoshizora:hoshizora /opt/hoshizora

# 9) systemd に登録して起動（app/hoshizora.service）
cat > /etc/systemd/system/hoshizora.service <<'EOF'
[Unit]
Description=Hoshizora Coffee reservation app (gunicorn)
After=network-online.target
Wants=network-online.target

[Service]
User=hoshizora
Group=hoshizora
EnvironmentFile=/etc/hoshizora/app.env
WorkingDirectory=/opt/hoshizora
ExecStart=/opt/hoshizora/venv/bin/gunicorn --workers 2 --bind 0.0.0.0:80 --access-logfile - app:app
# root ではないユーザーのまま 80 番ポートを使えるようにする
AmbientCapabilities=CAP_NET_BIND_SERVICE
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable --now hoshizora
echo "SETUP DONE"
