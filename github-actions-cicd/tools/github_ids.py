"""自分のリポジトリの ID を調べて、infra/cdk.json に書く値を表示する。

GitHub の公開 API を読むだけです。トークンやパスワードは使いません（公開リポジトリだけ調べられます）。

使い方:
  python github_ids.py kujira-student/kujira-gelato
"""
import argparse
import json
import re
import urllib.error
import urllib.request

API = "https://api.github.com/repos/"


def fetch_repo(full_name: str, base: str = API) -> dict:
    request = urllib.request.Request(
        base + full_name,
        headers={"Accept": "application/vnd.github+json", "User-Agent": "github-actions-cicd-handson"},
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        return json.load(response)


def context_of(repo: dict) -> dict:
    """GitHub の返事から、cdk.json の context に入れる 4 つの値を作る"""
    return {
        "githubOwner": repo["owner"]["login"],
        "githubOwnerId": str(repo["owner"]["id"]),
        "githubRepo": repo["name"],
        "githubRepoId": str(repo["id"]),
    }


def subject_prefix(ctx: dict) -> str:
    """2026-07-15 より後に作ったリポジトリの、sub の前半"""
    return f"repo:{ctx['githubOwner']}@{ctx['githubOwnerId']}/{ctx['githubRepo']}@{ctx['githubRepoId']}"


def main() -> None:
    p = argparse.ArgumentParser(description="リポジトリの ID を調べる（読むだけ）")
    p.add_argument("repository", help="ユーザー名/リポジトリ名")
    args = p.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9._-]+", args.repository):
        raise SystemExit("「ユーザー名/リポジトリ名」の形で指定してください（URL ではありません）")

    try:
        repo = fetch_repo(args.repository)
    except urllib.error.HTTPError as e:
        hints = {
            404: "見つかりません。名前のまちがいか、非公開のリポジトリです。",
            403: "回数の上限です（同じネットワークから 1 時間に 60 回まで）。時間をおいて試してください。",
            429: "回数の上限です。時間をおいて試してください。",
        }
        raise SystemExit(f"HTTP {e.code}: {hints.get(e.code, 'GitHub からエラーが返りました。')}") from None
    except urllib.error.URLError as e:
        raise SystemExit(f"GitHub につながりません: {e.reason}") from None

    ctx = context_of(repo)
    print("infra/cdk.json の context の 4 行を、次の値に変えてください。\n")
    for key, value in ctx.items():
        print(f'    "{key}": "{value}",')
    print(f"\n作成日: {repo.get('created_at', '不明')}")
    print(f"sub の前半（新しい形）: {subject_prefix(ctx)}")


if __name__ == "__main__":
    main()
