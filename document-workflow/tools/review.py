"""確認者として、確認待ちの申請を一覧・承認・差し戻しする（確認画面 review.html と同じ API を使う。06 章）。

    python review.py list                       # 確認待ちの一覧
    python review.py list --status APPROVED     # 状態を指定する
    python review.py show <claimId>             # 詳細（読み取り結果・理由・監査ログ）
    python review.py approve <claimId> --comment "遅延理由書を確認済み"
    python review.py return  <claimId> --comment "領収書の撮り直しをお願いします"
    python review.py approve <claimId> --set total=3960 --comment "合計を明細に合わせて修正"

合言葉は環境変数 REVIEWER_KEY か、infra/cdk.json の reviewerKey を使います。
"""
import argparse
import json

import api_client


def show_error(status: int, body: dict) -> None:
    print(f"エラー {status}: {body.get('message', body)}")


def cmd_list(args):
    status, body = api_client.call("GET", f"/api/review/claims?status={args.status}", reviewer=True)
    if status != 200:
        return show_error(status, body)
    print(f"状態: {body['status']}（{len(body['items'])} 件）")
    for it in body["items"]:
        total = it.get("total")
        amount = "-" if total is None else f"{total:,}"
        print(f"  {it['claimId']}  {(it.get('updatedAt') or '')[:19]}  {it.get('applicant') or '':8} "
              f"{it.get('category') or '':14} {(it.get('vendor') or '-')[:20]:20} {amount:>9} 円  "
              f"理由 {it.get('issueCount', 0)} 件")


def cmd_show(args):
    status, body = api_client.call("GET", f"/api/review/claims/{args.claim_id}", reviewer=True)
    if status != 200:
        return show_error(status, body)
    print(f"申請 {body['claimId']}  状態 {body['status']}  申請者 {body.get('applicant')}  ファイル {body.get('fileName')}")
    print(f"費用の種類 {body.get('category')}  目的 {body.get('purpose')}  人数 {body.get('attendees')}  "
          f"事前承認 {body.get('preApproved')}")
    print("\n読み取り結果（値・信頼度・根拠）:")
    conf, src = body.get("confidence", {}), body.get("confidenceSources", {})
    for k, v in (body.get("fields") or {}).items():
        if k == "items":
            for i, it in enumerate(v, 1):
                print(f"  明細 {i}: {it}")
            continue
        print(f"  {k:20} {str(v):30} {str(conf.get(k, '')):>6} {src.get(k, '')}")
    print("\n理由:")
    for i in body.get("issues", []):
        print(f"  [{i['severity']:6}] {i['code']:18} {i['message']}")
    print("\n監査ログ:")
    for a in body.get("audit", []):
        print(f"  {a['at'][:23]}  {a['actor']:12} {a['action']:20} {a['detail'][:80]}")


def parse_sets(sets: list[str], current: dict) -> dict:
    fields = dict(current)
    for s in sets or []:
        k, _, v = s.partition("=")
        v = v.strip()
        fields[k.strip()] = int(v) if v.isdigit() else v
    return fields


def cmd_decide(args, decision: str):
    fields = None
    if args.set:
        status, body = api_client.call("GET", f"/api/review/claims/{args.claim_id}", reviewer=True)
        if status != 200:
            return show_error(status, body)
        fields = parse_sets(args.set, body.get("fields") or {})
        status, chk = api_client.call("POST", f"/api/review/claims/{args.claim_id}/check", {"fields": fields},
                                      reviewer=True)
        print("修正した値でもう一度チェック:", chk.get("decision"), [i["code"] for i in chk.get("issues", [])])
    payload = {"decision": decision, "reviewer": args.reviewer, "comment": args.comment or ""}
    if fields is not None:
        payload["fields"] = fields
    status, body = api_client.call("POST", f"/api/review/claims/{args.claim_id}/decision", payload, reviewer=True)
    if status != 200:
        return show_error(status, body)
    print(json.dumps(body, ensure_ascii=False))
    print(f"→ ワークフローが再開しました。数秒後に python review.py show {args.claim_id} で状態を確認してください。")


def main():
    parser = argparse.ArgumentParser(description="確認者の操作")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("list", help="一覧")
    p.add_argument("--status", default="PENDING_REVIEW")
    p = sub.add_parser("show", help="詳細")
    p.add_argument("claim_id")
    for name in ("approve", "return"):
        p = sub.add_parser(name, help="承認" if name == "approve" else "差し戻し")
        p.add_argument("claim_id")
        p.add_argument("--comment", default="")
        p.add_argument("--reviewer", default="経理部 豆田")
        p.add_argument("--set", action="append", help="値を修正する（例: --set total=3960）")
    args = parser.parse_args()
    if args.cmd == "list":
        cmd_list(args)
    elif args.cmd == "show":
        cmd_show(args)
    else:
        cmd_decide(args, "approve" if args.cmd == "approve" else "return")


if __name__ == "__main__":
    main()
