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
