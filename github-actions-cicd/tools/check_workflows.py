"""ワークフローの安全の点検：よくある危ない書き方を探す。

ファイルを読むだけです。GitHub にも AWS にもつながりません。
見つけられるのは、下の RULES にあるものだけです。「0 件」は「安全」という意味ではありません。

使い方:
  python check_workflows.py ../sample-app/.github/workflows
  python check_workflows.py ../workflow-examples
"""
import argparse
import re
from pathlib import Path

import yaml

RULES = {
    "PIN": "アクションが、コミットの SHA（40 文字）で固定されていない",
    "INJECT": "外の人が書ける値を、run や script に直接うめこんでいる",
    "PRT": "pull_request_target を使っている",
    "PRT-CODE": "強い権限で動くワークフローが、プルリクエストのコードを取り出している",
    "PERM": "permissions が書かれていない",
    "WRITE-ALL": "permissions が write-all になっている",
    "LONG-KEY": "長く使えるアクセスキーを使っている",
    "TIMEOUT": "timeout-minutes が書かれていない",
}

# 外の人や、手で入力する人が、自由に書ける値
UNTRUSTED = re.compile(
    r"\$\{\{[^}]*?\b(github\.event\.(?:[\w.*-]*\.)?(?:title|body|message|name|email|label|ref)\b"
    r"|github\.head_ref|github\.ref_name|github\.event\.inputs\.|inputs\.)",
)


def triggers(workflow: dict) -> set[str]:
    on = workflow.get("on", workflow.get(True))  # PyYAML は on: を True と読む
    if isinstance(on, str):
        return {on}
    return set(on or [])


def check(workflow: dict) -> list[tuple[str, str]]:
    """(規則の名前, 場所) のリストを返す"""
    found: list[tuple[str, str]] = []
    events = triggers(workflow)
    if "pull_request_target" in events:
        found.append(("PRT", "on"))
    if workflow.get("permissions") == "write-all":
        found.append(("WRITE-ALL", "permissions"))

    for job_id, job in (workflow.get("jobs") or {}).items():
        if "permissions" not in workflow and "permissions" not in job:
            found.append(("PERM", job_id))
        if job.get("permissions") == "write-all":
            found.append(("WRITE-ALL", job_id))
        if "timeout-minutes" not in job and "uses" not in job:
            found.append(("TIMEOUT", job_id))

        # uses は、ステップのほかに、ジョブそのものにも書ける（再利用できるワークフロー）
        for number, step in enumerate([job, *job.get("steps", [])]):
            place = job_id if number == 0 else f"{job_id} のステップ {number}"
            uses = step.get("uses", "")
            if uses and not uses.startswith("./") and not re.search(r"@(?:[0-9a-f]{40}|sha256:[0-9a-f]{64})$", uses):
                found.append(("PIN", f"{place}: {uses}"))
            inputs = step.get("with") or {}
            for text in (step.get("run", ""), str(inputs.get("script", ""))):
                if UNTRUSTED.search(text):
                    found.append(("INJECT", place))
            if events & {"pull_request_target", "workflow_run"} and uses.startswith("actions/checkout@"):
                if re.search(r"head|merge", f"{inputs.get('ref', '')} {inputs.get('repository', '')}"):
                    found.append(("PRT-CODE", place))
            if "aws-access-key-id" in inputs or "AWS_ACCESS_KEY_ID" in (step.get("env") or {}):
                found.append(("LONG-KEY", place))
    return found


def main() -> None:
    p = argparse.ArgumentParser(description="ワークフローの安全の点検（読むだけ）")
    p.add_argument("folder", type=Path)
    args = p.parse_args()
    files = sorted([*args.folder.glob("*.yml"), *args.folder.glob("*.yaml")])
    if not files:
        raise SystemExit(f"{args.folder} に .yml がありません")

    total = 0
    for f in files:
        found = check(yaml.safe_load(f.read_text(encoding="utf-8")))
        total += len(found)
        print(f"■ {f.name}: {len(found)} 件")
        for rule, place in found:
            print(f"  ✗ [{rule}] {RULES[rule]} … {place}")
    print(f"\n合計 {total} 件")
    raise SystemExit(1 if total else 0)


if __name__ == "__main__":
    main()
