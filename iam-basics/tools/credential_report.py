"""IAM の認証情報レポートを作り、気をつけたい点だけを表示する（読むだけ）。

使い方:
    python credential_report.py
    python credential_report.py --save credential-report.csv   # CSV も保存する（.gitignore 済み）

表示すること:
    ・ルートユーザーの MFA・アクセスキー
    ・MFA のないコンソールユーザー
    ・有効なアクセスキー（あれば、使っていないものは消す候補）
    ・一度もサインインしていないユーザー
"""
import argparse
import csv
import io
import sys
import time

import boto3


def fetch_report(iam, wait_seconds=2, max_tries=15):
    """レポートの作成を頼み、できあがったら CSV の文字列を返す"""
    for _ in range(max_tries):
        state = iam.generate_credential_report()["State"]
        if state == "COMPLETE":
            break
        time.sleep(wait_seconds)
    content = iam.get_credential_report()["Content"]
    return content.decode("utf-8") if isinstance(content, bytes) else content


def check(rows):
    """注意点のリストを返す"""
    notes = []
    for row in rows:
        user = row["user"]
        if user == "<root_account>":
            if row["mfa_active"] != "true":
                notes.append("【重要】ルートユーザーに MFA がありません")
            if "true" in (row["access_key_1_active"], row["access_key_2_active"]):
                notes.append("【重要】ルートユーザーにアクセスキーがあります（削除してください）")
            continue
        if row["password_enabled"] == "true" and row["mfa_active"] != "true":
            notes.append(f"{user}: コンソールのパスワードがあるのに MFA がありません")
        for n in ("1", "2"):
            if row[f"access_key_{n}_active"] == "true":
                used = row[f"access_key_{n}_last_used_date"]
                notes.append(f"{user}: アクセスキー {n} が有効です（最後に使った日: {used}）")
        if row["password_enabled"] == "true" and row["password_last_used"] in ("no_information", "N/A"):
            notes.append(f"{user}: まだ一度もコンソールにサインインしていません")
    return notes


def main():
    parser = argparse.ArgumentParser(description="認証情報レポートの確認")
    parser.add_argument("--save", help="CSV を保存するファイル名")
    args = parser.parse_args()

    text = fetch_report(boto3.client("iam"))
    rows = list(csv.DictReader(io.StringIO(text)))
    if args.save:
        with open(args.save, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        print(f"CSV を {args.save} に保存しました。")

    print(f"{'ユーザー':<24}{'パスワード':<15}{'MFA':<8}{'キー1':<8}{'キー2':<8}最後のサインイン")
    for row in rows:
        print(
            f"{row['user']:<24}{row['password_enabled']:<15}{row['mfa_active']:<8}"
            f"{row['access_key_1_active']:<8}{row['access_key_2_active']:<8}{row['password_last_used']}"
        )
    notes = check(rows)
    print("\n気をつけたい点:" if notes else "\n気をつけたい点はありません。")
    for note in notes:
        print(f"  - {note}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
