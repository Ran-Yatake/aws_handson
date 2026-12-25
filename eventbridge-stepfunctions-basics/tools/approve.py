"""責任者の「承認・却下」：Step Functions で止まっている依頼に、返事を送る。

使い方（例）:
  python approve.py list                                        # 承認待ちの一覧
  python approve.py approve KR-0201101530-01                    # 承認する（SendTaskSuccess）
  python approve.py reject  KR-0201101530-01 --reason "日程が合わない"   # 却下する（SendTaskFailure）
  python approve.py approve --paste                             # メールのタスクトークンを貼り付けて承認する

★ 公開の「承認ボタン」（URL）は作りません。このツールは、あなたの AWS の認証情報（IAM の権限）で動くので、
  権限のない人は、トークンを知っていても承認できません。
"""
import argparse
import json
import sys

import boto3

from flow_common import execution_input, find_state_machine, history, pending_token


def waiting(sfn, arn: str) -> list[dict]:
    rows = []
    for page in sfn.get_paginator("list_executions").paginate(stateMachineArn=arn, statusFilter="RUNNING"):
        for ex in page["executions"]:
            token = pending_token(history(sfn, ex["executionArn"]))
            if token:
                rows.append({"name": ex["name"], "since": ex["startDate"], "token": token,
                             "req": execution_input(sfn, ex["executionArn"])})
    return rows


def main() -> None:
    p = argparse.ArgumentParser(description="承認待ちの依頼に、承認・却下の返事を送る")
    p.add_argument("action", choices=["list", "approve", "reject"])
    p.add_argument("request_id", nargs="?", help="依頼番号（list で確かめる）")
    p.add_argument("--reason", default="理由の記入なし", help="却下の理由")
    p.add_argument("--approver", default="manager", help="承認した人の役割（個人名は書かない）")
    p.add_argument("--paste", action="store_true", help="依頼番号の代わりに、メールのトークンを貼り付ける")
    p.add_argument("--yes", action="store_true", help="確認の質問を省く")
    p.add_argument("--state-machine", default="komorebi-request-flow")
    p.add_argument("--region", default="ap-northeast-1")
    args = p.parse_args()
    sfn = boto3.client("stepfunctions", region_name=args.region)

    if args.paste and args.action != "list":
        token = "".join(input("タスクトークンを貼り付けて Enter: ").split())
        label = "（貼り付けたトークンの依頼）"
        if not token:
            sys.exit("トークンが空です")
    else:
        rows = waiting(sfn, find_state_machine(sfn, args.state_machine))
        if args.action == "list":
            print(f"■ 承認待ち {len(rows)} 件")
            for r in rows:
                q = r["req"]
                print(f"  {q.get('request_id')}  {q.get('customer')}  {q.get('amount', 0):,} 円  "
                      f"訪問日 {q.get('visit_date')}  開始 {r['since']:%m/%d %H:%M}")
            return
        if not args.request_id:
            sys.exit("依頼番号を指定してください（python approve.py list で確かめられます）")
        hit = [r for r in rows if r["req"].get("request_id") == args.request_id]
        if not hit:
            sys.exit(f"承認待ちの {args.request_id} は見つかりません（もう返事をした・期限切れ・番号の間違い）")
        token, label = hit[0]["token"], args.request_id

    word = "承認" if args.action == "approve" else "却下"
    if not args.yes and input(f"{label} を{word}します。よいですか？ (y/n): ").strip().lower() != "y":
        sys.exit("やめました。")
    try:
        if args.action == "approve":
            sfn.send_task_success(taskToken=token, output=json.dumps(
                {"decision": "approved", "approver": args.approver}, ensure_ascii=False))
        else:
            # error の名前は、ステートマシンの Catch の ErrorEquals（Rejected）と合わせる
            sfn.send_task_failure(taskToken=token, error="Rejected", cause=args.reason)
    except (sfn.exceptions.TaskTimedOut, sfn.exceptions.TaskDoesNotExist):
        sys.exit("この依頼は、もう待っていません（期限切れ・返事ずみ・実行の停止）。")
    except sfn.exceptions.InvalidToken:
        sys.exit("トークンの形が正しくありません（途中で切れていないか確かめてください）。")
    print(f"{label} を{word}しました。")


if __name__ == "__main__":
    main()
