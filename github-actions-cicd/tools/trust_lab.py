"""信頼ポリシーの実験室：だれがロールを引き受けられるかを、AWS につながずに判定する。

IAM の本当の評価の、ごく一部だけをまねています。対応しているのは次のものだけです。
  Effect: Allow ／ Action: sts:AssumeRoleWithWebIdentity
  条件: StringEquals・StringLike（値は 1 つでもリストでもよい）
対応していない書き方があると、判定せずにエラーで止まります。
Principal（どの OIDC プロバイダーか）は調べません。

使い方:
  python trust_lab.py ../trust-examples/good-staging.json
  python trust_lab.py ../trust-examples            （フォルダの中を全部）
  python trust_lab.py my.json --owner kujira-student@1001 --repo kujira-gelato@2002
"""
import argparse
import json
import re
from pathlib import Path

ISSUER = "token.actions.githubusercontent.com:"
EXAMPLES = Path(__file__).resolve().parent.parent / "trust-examples"
SUPPORTED = {"StringEquals", "StringLike"}


def read_json(path: Path):
    """PowerShell の > で作ったファイル（UTF-16）も読めるようにする"""
    raw = path.read_bytes()
    encoding = "utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig"
    return json.loads(raw.decode(encoding))


def as_list(value) -> list:
    return value if isinstance(value, list) else [value]


def like(pattern: str, value: str) -> bool:
    """IAM の StringLike：* は 0 文字以上、? は 1 文字。ほかの記号はそのままの文字"""
    regex = "".join(".*" if c == "*" else "." if c == "?" else re.escape(c) for c in pattern)
    return re.fullmatch(regex, value, re.DOTALL) is not None


def allows(policy: dict, claims: dict) -> bool:
    """この中身のトークンで、ロールを引き受けられるか"""
    for st in as_list(policy["Statement"]):
        if st.get("Effect") != "Allow" or as_list(st.get("Action")) != ["sts:AssumeRoleWithWebIdentity"]:
            raise ValueError("対応しているのは Allow と sts:AssumeRoleWithWebIdentity だけです")
        conditions = st.get("Condition", {})
        if set(conditions) - SUPPORTED:
            raise ValueError(f"対応していない条件です: {sorted(set(conditions) - SUPPORTED)}")

        ok = True
        for operator, pairs in conditions.items():
            for key, wanted in pairs.items():
                if not key.lower().startswith(ISSUER):
                    raise ValueError(f"対応していないキーです: {key}")
                actual = claims.get(key[len(ISSUER):].lower())
                # 値が複数あるときは「どれか 1 つ」。条件が複数あるときは「すべて」。項目がなければ不一致
                match = (lambda w: w == actual) if operator == "StringEquals" else (lambda w: like(w, actual))
                ok = ok and actual is not None and any(match(w) for w in as_list(wanted))
        if ok:
            return True
    return False


def load_tokens(owner: str, repo: str) -> list[dict]:
    text = (EXAMPLES / "tokens.json").read_text(encoding="utf-8")
    return json.loads(text.replace("{owner}", owner).replace("{repo}", repo))


def report(name: str, policy: dict, tokens: list[dict]) -> int:
    """結果の表を出して、「自分のリポジトリの外から引き受けられる」数を返す"""
    print(f"■ {name}")
    outsiders = 0
    for t in tokens:
        ok = allows(policy, t["claims"])
        danger = ok and t["who"] == "他人"
        outsiders += danger
        print(f"  {'○ 許可' if ok else '－ 拒否'}  [{t['who']}] {t['name']}{'   ★ 危険！' if danger else ''}")
    print()
    return outsiders


def main() -> None:
    p = argparse.ArgumentParser(description="信頼ポリシーの判定（AWS にはつながない）")
    p.add_argument("path", type=Path, help="信頼ポリシーの JSON か、それが入ったフォルダ")
    p.add_argument("--owner", default="kujira-student@1001", help="sub の、持ち主の部分")
    p.add_argument("--repo", default="kujira-gelato@2002", help="sub の、リポジトリの部分")
    p.add_argument("--show-sub", action="store_true", help="判定に使うトークンの sub も表示する")
    args = p.parse_args()

    tokens = load_tokens(args.owner, args.repo)
    if args.show_sub:
        print("■ 判定に使うトークン")
        for t in tokens:
            print(f"  [{t['who']}] {t['name']}\n      sub = {t['claims']['sub']}\n      ref = {t['claims']['ref']}")
        print()

    files = sorted(f for f in args.path.glob("*.json") if f.name != "tokens.json") if args.path.is_dir() else [args.path]
    total = 0
    for f in files:
        try:
            total += report(f.name, read_json(f), tokens)
        except (ValueError, KeyError) as e:
            raise SystemExit(f"{f.name}: 判定できません（{e}）") from None
    print(f"他人が引き受けられる組み合わせ: {total} 件")


if __name__ == "__main__":
    main()
