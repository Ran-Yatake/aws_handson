"""組織の CloudTrail のログを読んで、「どのアカウントで、だれが、何をしたか」をまとめる。

ログは、パソコンのフォルダーから読みます。AWS には接続しません。
  B コース: 教材に入っているサンプル（lab/sample-logs）を読む
  A コース: 07 章の aws s3 cp で、自分のログをダウンロードしてから読む

使い方:
  python trail_report.py ../lab/sample-logs                 まとめ
  python trail_report.py ../lab/sample-logs --watch         注意して見たい操作だけ
  python trail_report.py ../lab/sample-logs --denied        拒否された操作と、止めたポリシーの種類
  python trail_report.py ../lab/sample-logs --event DeleteTable   1 つの操作をくわしく見る
"""
from __future__ import annotations

import argparse
import gzip
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

JST = timezone(timedelta(hours=9))
ORG_FILE = Path(__file__).resolve().parent.parent / "lab" / "organization.json"

# 注意して見たい操作（イベント名: 理由）。必要に応じて増やす
WATCH = {
    "StopLogging": "ログを止める",
    "DeleteTrail": "ログの設定を消す",
    "UpdateTrail": "ログの設定を変える",
    "CreateAccessKey": "長期のアクセスキーを作る",
    "AttachPolicy": "組織のポリシーを付ける",
    "DetachPolicy": "組織のポリシーを外す",
    "DisablePolicyType": "ポリシーの種類ごと止める",
    "LeaveOrganization": "組織から抜ける",
    "CreateAccountAssignment": "アカウントへ入れる人を増やす",
    "DeleteTable": "テーブルを消す",
    "DeleteDBInstance": "データベースを消す",
    "DeleteBucket": "バケットを消す",
}
STRONG_ROLE = "OrganizationAccountAccessRole"  # 切り替えたら知らせたい、強い権限のロール


def read_records(folder: Path):
    """フォルダーの中の .json と .json.gz を全部読んで、イベントを 1 件ずつ返す。"""
    for path in sorted(p for p in folder.rglob("*") if p.name.endswith((".json", ".json.gz"))):
        if "CloudTrail-Digest" in path.parts:
            continue  # ダイジェスト（改ざんの確認用のファイル）は、イベントの記録ではない
        raw = gzip.decompress(path.read_bytes()) if path.suffix == ".gz" else path.read_bytes()
        yield from json.loads(raw).get("Records", [])


def account_of(ev: dict) -> str:
    return ev.get("recipientAccountId") or ev.get("userIdentity", {}).get("accountId", "不明")


def who(ev: dict) -> str:
    """人が読みやすい名前にする。Identity Center の人は「許可セット / ユーザー名」になる。"""
    u = ev.get("userIdentity", {})
    if u.get("type") == "Root":
        return "ルートユーザー"
    if u.get("type") == "AWSService":
        return f"AWS のサービス（{u.get('invokedBy', '')}）"
    if u.get("type") == "AssumedRole":
        role, _, session = u.get("arn", "").split(":assumed-role/")[-1].partition("/")
        if role.startswith("AWSReservedSSO_"):
            role = role.removeprefix("AWSReservedSSO_").rsplit("_", 1)[0]
        return f"{role} / {session}"
    return u.get("userName") or u.get("arn") or u.get("type", "不明")


def denied(ev: dict) -> bool:
    code = ev.get("errorCode", "")
    return "AccessDenied" in code or "Unauthorized" in code


def stopped_by(ev: dict) -> str:
    """エラーの文から、止めたポリシーの種類を読み取る（文の形はサービスによって違うことがある）。"""
    msg = ev.get("errorMessage", "")
    for word, name in (
        ("service control policy", "SCP"),
        ("resource control policy", "RCP"),
        ("permissions boundary", "境界"),
        ("session policy", "セッションポリシー"),
        ("resource-based policy", "リソースベースのポリシー"),
        ("identity-based policy", "ID ベースのポリシー"),
    ):
        if word in msg:
            return f"{name} の Deny" if "explicit deny" in msg else f"{name}に Allow がない"
    return "文からは分からない"


def watch_reason(ev: dict) -> str | None:
    if ev.get("userIdentity", {}).get("type") == "Root":
        return "ルートユーザーが使われた"
    role = str((ev.get("requestParameters") or {}).get("roleArn", ""))
    if ev["eventName"] == "AssumeRole" and role.endswith(f"role/{STRONG_ROLE}"):
        return "強い権限のロールに切り替えた"
    # 画面での切り替え（SwitchRole）は、requestParameters が空で、切り替えた後のロールが userIdentity に入る
    if ev["eventName"] == "SwitchRole" and f":assumed-role/{STRONG_ROLE}/" in ev.get("userIdentity", {}).get("arn", ""):
        return "強い権限のロールに切り替えた"
    if ev["eventName"] == "ConsoleLogin" and "breakglass" in who(ev):
        return "緊急用のユーザーがサインインした"
    return WATCH.get(ev["eventName"])


def jst(ev: dict) -> str:
    t = datetime.strptime(ev["eventTime"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    return t.astimezone(JST).strftime("%m-%d %H:%M:%S")


def account_names() -> dict[str, str]:
    data = json.loads(ORG_FILE.read_text(encoding="utf-8"))
    return {v["id"]: k for k, v in data["accounts"].items()}


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description="CloudTrail のログのまとめ（AWS には接続しない）")
    p.add_argument("folder", type=Path)
    p.add_argument("--watch", action="store_true", help="注意して見たい操作だけを表示する")
    p.add_argument("--denied", action="store_true", help="拒否された操作だけを表示する")
    p.add_argument("--event", help="イベント名（例: DeleteTable）")
    args = p.parse_args(argv)
    if not args.folder.is_dir():
        print(f"フォルダーがありません: {args.folder}")
        return 2
    events = sorted(read_records(args.folder), key=lambda e: e["eventTime"])
    if not events:
        print("イベントが 1 件もありません。フォルダーの場所と、ダウンロードが終わっているかを確かめてください。")
        return 1
    names = account_names()

    def label(ev: dict) -> str:
        a = account_of(ev)
        return f"{a}（{names[a]}）" if a in names else a

    if args.event:
        hit = [e for e in events if e["eventName"].lower() == args.event.lower()]
        for e in hit:
            print(f"■ {e['eventName']}  {jst(e)}（日本時間）")
            print(f"  アカウント：{label(e)}")
            print(f"  だれが    ：{who(e)}")
            print(f"  どこから  ：{e.get('sourceIPAddress')}  リージョン：{e.get('awsRegion')}")
            print(f"  中身      ：{json.dumps(e.get('requestParameters'), ensure_ascii=False)}")
            print(f"  結果      ：{'拒否。' + stopped_by(e) if denied(e) else e.get('errorCode') or '成功'}")
        print(f"{len(hit)} 件")
        return 0

    if args.watch or args.denied:
        count = 0
        for e in events:
            reason = watch_reason(e)
            if (args.watch and not reason) or (args.denied and not denied(e)):
                continue
            count += 1
            result = f"拒否（{stopped_by(e)}）" if denied(e) else "成功"
            note = f"  … {reason}" if args.watch else ""
            print(f"{jst(e)}  {label(e)}  {who(e)}  {e['eventName']}  {result}{note}")
        print(f"\n{count} 件")
        return 0

    by_account = defaultdict(list)
    for e in events:
        by_account[label(e)].append(e)
    print(f"イベント {len(events)} 件、アカウント {len(by_account)} 個\n")
    for name, evs in sorted(by_account.items()):
        ng = sum(denied(e) for e in evs)
        print(f"■ {name}  {len(evs)} 件（うち拒否 {ng} 件）")
        for person, n in Counter(who(e) for e in evs).most_common():
            print(f"    {person}: {n} 件")
    print("\n次の一歩: --watch（注意する操作）、--denied（拒否された操作）、--event 名前（くわしく見る）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
