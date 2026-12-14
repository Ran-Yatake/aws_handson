"""評価用の質問（evaluation/questions.json）をまとめて API に流し、採点用の CSV を作るスクリプト

使い方（tools フォルダで、venv を有効にしてから）:
  python evaluate.py                  # すべての質問を、アプリの既定（mode=app）で実行
  python evaluate.py --mode rag       # RetrieveAndGenerate で実行して比べる
  python evaluate.py --ids Q09,Q17    # 一部の質問だけ実行
  python evaluate.py --no-guardrail   # ガードレールなしで実行して比べる

結果は evaluation/results-<日時>-<mode>.csv に保存されます（Excel で開けるよう BOM 付き UTF-8）。
CSV の「採点_」で始まる列に、自分で点数を記入してください（07 章）。
"""

import argparse
import csv
import datetime
import json
import pathlib
import time

from ask import call_api, resolve_api_url

ROOT = pathlib.Path(__file__).resolve().parent.parent
QUESTIONS = ROOT / "evaluation" / "questions.json"

COLUMNS = [
    "id", "type", "question", "expected_answer", "expected_sources",
    "answer", "cited_sources", "all_sources", "guardrail_intervened", "guardrail_findings", "elapsed_ms",
    "採点_正確さ(0-2)", "採点_出典(0-1)", "採点_分からない対応(0-1)", "メモ",
]


def main():
    parser = argparse.ArgumentParser(description="評価用の質問をまとめて実行し、CSV に保存する")
    parser.add_argument("--mode", choices=["app", "rag"], default="app")
    parser.add_argument("--ids", help="実行する質問の ID（カンマ区切り。例: Q01,Q09）")
    parser.add_argument("--no-guardrail", action="store_true", help="ガードレールを使わない")
    parser.add_argument("--interval", type=float, default=1.0, help="質問の間隔（秒）")
    parser.add_argument("--api-url", help="API の URL（省略するとスタックの出力から読み込む）")
    args = parser.parse_args()

    questions = json.loads(QUESTIONS.read_text(encoding="utf-8"))["questions"]
    if args.ids:
        wanted = {i.strip() for i in args.ids.split(",")}
        questions = [q for q in questions if q["id"] in wanted]
    api_url = resolve_api_url(args.api_url)

    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M")
    suffix = "-noguard" if args.no_guardrail else ""
    out = ROOT / "evaluation" / f"results-{stamp}-{args.mode}{suffix}.csv"

    rows = []
    for i, q in enumerate(questions, start=1):
        print(f"[{i}/{len(questions)}] {q['id']} {q['question'][:40]}")
        try:
            data = call_api(api_url, q["question"], args.mode, guardrail=not args.no_guardrail)
        except SystemExit as err:  # API のエラーも記録して次へ進む
            data = {"answer": f"（エラー）{err}", "sources": [], "citedNumbers": [], "guardrail": {}}
        cited = set(data.get("citedNumbers") or [])
        sources = data.get("sources", [])
        guardrail = data.get("guardrail") or {}
        rows.append({
            "id": q["id"],
            "type": q["type"],
            "question": q["question"],
            "expected_answer": q["expected_answer"],
            "expected_sources": " / ".join(q.get("expected_sources", [])),
            "answer": data.get("answer", ""),
            "cited_sources": " / ".join(sorted({s["file"] for s in sources if s["number"] in cited})),
            "all_sources": " / ".join(f"[{s['number']}]{s['file']}" for s in sources),
            "guardrail_intervened": "はい" if guardrail.get("intervened") else "",
            "guardrail_findings": " / ".join(f"{f['policy']}:{f['name']}:{f['action']}" for f in guardrail.get("findings", [])),
            "elapsed_ms": data.get("elapsedMs", ""),
        })
        time.sleep(args.interval)

    with out.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    print(f"\n保存しました: {out}")
    print("CSV を開いて「採点_」の列に点数を記入しましょう（07 章の採点基準を参照）。")


if __name__ == "__main__":
    main()
