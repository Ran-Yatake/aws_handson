"""make_samples.py で作った書類を、決められた申請の内容でまとめて申請し、期待どおりの行き先になるかを見る（05 章）。

    python scenarios.py                # 全部（01 を先に申請し、終わってから残りを続けて申請する）
    python scenarios.py --only 03,05   # ファイル名の先頭の番号で選ぶ
    python scenarios.py --list         # 一覧だけ表示する

01 と同じファイルをもう一度申請する「二重提出」も、最後に自動で試します（--only を付けたときは試しません）。
"""
import argparse
import json
import sys
import time
from pathlib import Path

import api_client
from submit import default_email

SAMPLES = Path(__file__).resolve().parent / "samples"
SETTLED = api_client.FINAL_STATUSES | {"PENDING_REVIEW"}


def load() -> list[dict]:
    path = SAMPLES / "answers.json"
    if not path.exists():
        sys.exit("samples/answers.json がありません。先に python make_samples.py を実行してください（02 章）。")
    return json.loads(path.read_text(encoding="utf-8"))


def submit(s: dict, email: str, label: str | None = None) -> str | None:
    c = s["claim"]
    print(f"\n=== {label or s['file']}: {s['description']}")
    return api_client.submit_file(SAMPLES / s["file"], "星野 まめ子", email, c["category"], c["purpose"],
                                  c.get("attendees", 0), c.get("preApproved", False), c.get("hostIsManager", False),
                                  wait=False)


def wait_all(pending: dict, timeout_sec: int = 300) -> dict:
    print(f"\n{len(pending)} 件の結果を待っています（数十秒〜数分）…")
    results, started = {}, time.time()
    while len(results) < len(pending) and time.time() - started < timeout_sec:
        for claim_id, (label, _) in pending.items():
            if claim_id in results:
                continue
            info = api_client.get_claim(claim_id)
            if info.get("status") in SETTLED:
                results[claim_id] = info
                print(f"  {time.time() - started:5.1f} 秒  {label:34} {info['status']}")
        time.sleep(3)
    return results


def actual_decision(info: dict) -> str:
    if info.get("status") == "PENDING_REVIEW":
        return "REVIEW"
    if info.get("status") == "FAILED":
        return "FAILED"
    return info.get("decision") or info.get("status", "?")


def main():
    parser = argparse.ArgumentParser(description="サンプルの書類をまとめて申請する")
    parser.add_argument("--only", help="ファイル名の先頭の番号（例: 03,05）")
    parser.add_argument("--email", default=None, help="結果を受け取るメールアドレス")
    parser.add_argument("--list", action="store_true", help="一覧だけ表示する")
    args = parser.parse_args()
    samples = load()
    if args.list:
        for s in samples:
            tag = "（練習用・申請しない）" if s.get("practice") else ""
            print(f"{s['file']:32} 期待: {s['expect']:12} {s['description']}{tag}")
        return
    email = args.email or default_email()
    chosen = [s for s in samples if not s.get("practice")]  # 練習用（00_）は申請しない
    if args.only:
        nums = {n.strip().zfill(2) for n in args.only.split(",")}
        chosen = [s for s in chosen if s["file"][:2] in nums]

    pending: dict = {}
    first = [s for s in chosen if s["file"].startswith("01_")]
    rest = [s for s in chosen if not s["file"].startswith("01_")]
    if first:  # 01 を先に終わらせる（二重提出のチェックの「元」になるため）
        cid = submit(first[0], email)
        if cid:
            pending[cid] = (first[0]["file"], first[0])
            wait_all({cid: pending[cid]})
    for s in rest:
        cid = submit(s, email)
        if cid:
            pending[cid] = (s["file"], s)
        time.sleep(0.5)
    if first and not args.only:
        dup = dict(first[0], expect="AUTO_RETURN", expectCodes=["DUPLICATE_FILE"],
                   description="01 と同じファイルをもう一度申請する（二重提出）")
        cid = submit(dup, email, label="01_receipt_ok.png（2 回目）")
        if cid:
            pending[cid] = ("01_receipt_ok.png（2 回目）", dup)

    results = wait_all(pending)
    print("\n" + "=" * 100)
    print(f"{'ファイル':34} {'期待':12} {'結果':12} 理由（INFO を除く）")
    print("-" * 100)
    hit = 0
    for cid, (label, s) in pending.items():
        info = results.get(cid, {})
        got = actual_decision(info) if info else "（未完了）"
        codes = [i["code"] for i in info.get("issues", []) if i["severity"] != "INFO"]
        ok = got == s["expect"]
        hit += ok
        print(f"{label:34} {s['expect']:12} {got:12} {'OK ' if ok else '★ '}{', '.join(codes)}")
        print(f"{'':34} claimId={cid}")
    print("-" * 100)
    print(f"{hit} / {len(pending)} 件が期待どおり。★ は期待と違うもの（読み取りの結果しだいで変わることがあります。05 章）")


if __name__ == "__main__":
    main()
