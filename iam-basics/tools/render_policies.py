"""policies/ の JSON の <ACCOUNT_ID> を自分のアカウント ID に置き換えたコピーを作る。

使い方:
    python render_policies.py --account-id 123456789012
    python render_policies.py            # アカウント ID を STS（get-caller-identity）で調べる（boto3 と認証情報が必要）

出力先: policies/out/（.gitignore 済み）。元のファイルは書き換えない。
コンソールに貼るときは、out/ の中のファイルを開いて、中身をそのままコピーする。
"""
import argparse
import json
import pathlib
import re
import sys

POLICIES_DIR = pathlib.Path(__file__).resolve().parent.parent / "policies"
OUT_DIR = POLICIES_DIR / "out"


def detect_account_id():
    """STS でサインイン中のアカウント ID を調べる"""
    import boto3  # アカウント ID を指定しないときだけ使う

    return boto3.client("sts").get_caller_identity()["Account"]


def render(account_id):
    OUT_DIR.mkdir(exist_ok=True)
    count = 0
    for src in sorted(POLICIES_DIR.glob("*.json")):
        text = src.read_text(encoding="utf-8").replace("<ACCOUNT_ID>", account_id)
        json.loads(text)  # 壊れていないか確かめる
        (OUT_DIR / src.name).write_text(text, encoding="utf-8")
        count += 1
        print(f"  {src.name}")
    print(f"{count} 個のファイルを {OUT_DIR} に書き出しました。")


def main():
    parser = argparse.ArgumentParser(description="ポリシーの <ACCOUNT_ID> を置き換える")
    parser.add_argument("--account-id", help="12 桁のアカウント ID（省略すると STS で調べる）")
    args = parser.parse_args()

    account_id = args.account_id or detect_account_id()
    if not re.fullmatch(r"\d{12}", account_id):
        sys.exit(f"アカウント ID は 12 桁の数字で指定してください: {account_id}")
    render(account_id)


if __name__ == "__main__":
    main()
