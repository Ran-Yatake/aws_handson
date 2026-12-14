"""Q&A API（POST /ask）に質問を送って、結果を見やすく表示するスクリプト

使い方（tools フォルダで、venv を有効にしてから）:
  python ask.py "出張の宿泊費の上限は？"
  python ask.py "出張の宿泊費の上限は？" --mode retrieve        # 検索だけ（Retrieve API）
  python ask.py "出張の宿泊費の上限は？" --mode rag             # RetrieveAndGenerate API
  python ask.py "会議室の予約方法は？" --department general-affairs  # 部署で絞り込む
  python ask.py "田中さんの年収は？" --no-guardrail             # ガードレールなしで比べる
  python ask.py "..." --json                                    # API の応答をそのまま表示

API の URL は、スタックの出力 ApiUrl から自動で読み込みます（--api-url で指定も可）。
"""

import argparse
import json
import urllib.error
import urllib.request


def call_api(api_url, question, mode="app", department=None, guardrail=True, timeout=60):
    body = {"question": question, "mode": mode, "guardrail": guardrail}
    if department:
        body["department"] = department
    req = urllib.request.Request(
        api_url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            return json.loads(res.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        detail = err.read().decode("utf-8", errors="replace")
        raise SystemExit(f"API がエラーを返しました（HTTP {err.code}）: {detail}")
    except (urllib.error.URLError, TimeoutError) as err:
        raise SystemExit(f"API に接続できませんでした: {err}")


def resolve_api_url(api_url):
    if api_url:
        return api_url
    from stack_outputs import get_outputs  # boto3 が必要なのはここだけ
    return get_outputs()["ApiUrl"]


def print_result(data):
    print(f"\n■ モード: {data['mode']}　モデル: {data.get('model')}　時間: {data.get('elapsedMs')} ms")
    guardrail = data.get("guardrail") or {}
    if guardrail.get("intervened"):
        print("■ ガードレールが介入しました")
        for f in guardrail.get("findings", []):
            score = f"（スコア {f['score']:.2f} / しきい値 {f['threshold']}）" if f.get("score") is not None else ""
            print(f"   - [{f['stage']}] {f['policy']}: {f['name']} → {f['action']}{score}")

    if data.get("answer"):
        print("\n■ 回答")
        print(data["answer"])

    print("\n■ 出典（検索で見つかったチャンク）")
    cited = set(data.get("citedNumbers") or [])
    for s in data.get("sources", []):
        mark = "★" if s["number"] in cited else "  "
        score = f"{s['score']:.3f}" if isinstance(s.get("score"), (int, float)) else "-"
        snippet = " ".join(s["text"].split())[:70]
        print(f" {mark}[{s['number']}] {s['title'] or s['file']}（{s['file']}） score={score}")
        print(f"       {snippet}…")
    if cited:
        print("\n ★ = 回答の中で引用された出典")


def main():
    parser = argparse.ArgumentParser(description="Q&A API に質問する")
    parser.add_argument("question", help="質問の文章")
    parser.add_argument("--mode", choices=["app", "rag", "retrieve"], default="app")
    parser.add_argument("--department", help="部署で絞り込む（例: hr, it, general-affairs）")
    parser.add_argument("--no-guardrail", action="store_true", help="ガードレールを使わない")
    parser.add_argument("--api-url", help="API の URL（省略するとスタックの出力から読み込む）")
    parser.add_argument("--json", action="store_true", help="API の応答（JSON）をそのまま表示する")
    args = parser.parse_args()

    data = call_api(resolve_api_url(args.api_url), args.question, args.mode,
                    args.department, not args.no_guardrail)
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        print_result(data)


if __name__ == "__main__":
    main()
