"""エージェントと話す画面。

  python tools/chat.py --user staff-a                     手元で動かす（まねのモデル）
  python tools/chat.py --user staff-a --model haiku       手元で動かす（本物のモデル。料金がかかる）
  python tools/chat.py --user staff-a --remote            AWS に置いたエージェントを使う（05 章から）

  話している途中で使えるもの:
    /list  /show 番号  /approve 番号  /reject 番号  /user 名前  /new  /quit
  （番号は、いちばん新しい承認待ちなら省ける）
"""
import argparse
import getpass
import json
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime

import common
from facility import approvals, loop, seed
from facility.guard import KeywordGuard
from facility.identity import User
from facility.models import open_model
from facility.store import MemoryStore


class Local:
    """手元用。データは、プログラムを終えると消える"""

    def __init__(self, args):
        self.subs = {name: f"local-{name}" for name in seed.USERS}
        now = datetime.now(approvals.JST)
        self.now = (lambda: datetime.fromisoformat(args.now).replace(tzinfo=approvals.JST)) if args.now else (lambda: datetime.now(approvals.JST))
        self.store = MemoryStore(self.now().date() if args.now else now.date(), self.subs, args.inject)
        self.model, self.model_id = open_model(args.model)
        self.guard, self.prompt = None if args.no_guard else KeywordGuard(), args.prompt
        self.login(args.user)

    def login(self, name: str) -> None:
        self.user = User(self.subs[name], name, seed.USERS[name])
        self.new()

    def new(self) -> None:
        self.session = loop.new_session(self.user, self.now(), self.prompt)

    def ask(self, text: str) -> dict:
        r = loop.run_turn(self.model, self.model_id, self.store, self.session, text, self.now(), self.guard)
        return {"reply": r.reply, "stopped": r.stopped, "tools": r.tool_calls,
                "pending": [approvals.public(a, self.now()) for a in r.pending],
                "usage": {"modelCalls": r.model_calls, "inputTokens": r.input_tokens, "outputTokens": r.output_tokens}}

    def approvals(self) -> list:
        return approvals.list_for(self.store, self.user, self.now())

    def decide(self, action: str, aid: str) -> dict:
        try:
            if action == "show":
                return approvals.public(approvals.load(self.store, self.user, aid), self.now())
            return getattr(approvals, action)(self.store, self.user, aid, self.now())
        except approvals.ApprovalError as e:
            return {"error": e.code, "message": str(e)}

    def close(self) -> None:
        pass


class Remote:
    """AWS 用。エージェントと承認の API を、同じ人のトークンで呼ぶ。トークンはファイルに残さない"""

    def __init__(self, args):
        import boto3
        from botocore import UNSIGNED
        from botocore.config import Config

        self.out = common.outputs()
        # サインインは、AWS の認証情報なしで呼べる API
        self.cognito = boto3.client("cognito-idp", region_name=common.REGION, config=Config(signature_version=UNSIGNED))
        self.sid = ""
        self.login(args.user)

    def login(self, name: str) -> None:
        self.close()
        password = getpass.getpass(f"{name} のパスワード: ")
        try:
            r = self.cognito.initiate_auth(AuthFlow="USER_PASSWORD_AUTH", ClientId=self.out["UserPoolClientId"],
                                           AuthParameters={"USERNAME": name, "PASSWORD": password})
        except self.cognito.exceptions.NotAuthorizedException:
            raise SystemExit("ユーザー名かパスワードが違います。") from None
        self.token = r["AuthenticationResult"]["AccessToken"]
        self.new()

    def new(self) -> None:
        self.close()
        self.sid = "chat-" + secrets.token_hex(20)  # 33 文字以上が必要

    def _http(self, method: str, url: str, body=None, headers=None) -> dict:
        for attempt in range(4):
            req = urllib.request.Request(url, method=method, data=None if body is None else json.dumps(body).encode(),
                                         headers={"Authorization": f"Bearer {self.token}", "Content-Type": "application/json", **(headers or {})})
            try:
                with urllib.request.urlopen(req, timeout=120) as r:
                    raw = r.read()
                    return json.loads(raw) if raw else {}
            except urllib.error.HTTPError as e:
                raw = e.read().decode(errors="replace")
                # 会話の準備中や混み合いは、少し待ってやり直す（409 は、承認の API では「できない」の意味）
                if e.code == 429 or (e.code == 409 and "RetryableConflict" in raw + str(e.headers)):
                    time.sleep(2 ** attempt)
                    continue
                try:
                    data = json.loads(raw)
                except ValueError:
                    data = {}
                hint = {401: "サインインの期限が切れたようです。/user でサインインし直してください。",
                        403: "この会話や操作は許されていません。/new で新しい会話を始めてください。",
                        424: "エージェントのプログラムが起動できていないようです。05 章と 09 章の「困ったとき」を見てください。"}
                return {"error": data.get("error") or f"HTTP {e.code}",
                        "message": data.get("message") or hint.get(e.code) or raw[:300]}
            except (urllib.error.URLError, TimeoutError):
                # 送り直すと同じ申請が 2 つできるかもしれないので、自動ではやり直さない
                return {"error": "NO_REPLY", "message": "返事を受け取れませんでした。/list で、申請ができていないか確かめてから、もう一度試してください。"}
        return {"error": "BUSY", "message": "混み合っています。少し待ってください。"}

    def _runtime(self, tail: str) -> str:
        arn = urllib.parse.quote(self.out["RuntimeArn"], safe="")
        return f"https://bedrock-agentcore.{common.REGION}.amazonaws.com/runtimes/{arn}/{tail}?qualifier=DEFAULT"

    def _sid_header(self) -> dict:
        return {"X-Amzn-Bedrock-AgentCore-Runtime-Session-Id": self.sid}

    def ask(self, text: str) -> dict:
        r = self._http("POST", self._runtime("invocations"), {"prompt": text}, self._sid_header())
        return r if "reply" in r else {"reply": f"（エラー {r.get('error')}）{r.get('message')}"}

    def approvals(self) -> list:
        r = self._http("GET", f"{self.out['ApprovalsApiUrl']}/approvals")
        if "approvals" not in r:
            print(f"  （エラー {r.get('error')}）{r.get('message')}")
        return r.get("approvals", [])

    def decide(self, action: str, aid: str) -> dict:
        path = f"{self.out['ApprovalsApiUrl']}/approvals/{urllib.parse.quote(aid, safe='')}"
        return self._http("GET", path) if action == "show" else self._http("POST", f"{path}/{action}")

    def close(self) -> None:
        """会話の microVM を、すぐに止める（止めなくても、使わない時間が 5 分続くと止まる）"""
        if self.sid:
            self._http("POST", self._runtime("stopruntimesession"), {}, self._sid_header())
            self.sid = ""


def show_approval(a: dict) -> None:
    print(f"  [{a['status']}] {a['approvalId']}  {a['summary']}")
    print(f"     申請した人: {a['requestedBy']} / 承認する人: {a['approver']} / 期限: {a['expiresAt']}"
          + (f" / 番号: {a['resultId']}" if a.get("resultId") else ""))


def command(app, line: str) -> bool:
    """/ で始まる命令を実行する。終わるときは False を返す"""
    name, _, arg = line[1:].partition(" ")
    arg = arg.strip()
    if name == "quit":
        return False
    if name == "new":
        app.new()
        print("新しい会話を始めました。")
    elif name == "user" and arg in seed.USERS:
        app.login(arg)
        print(f"{arg} になりました。新しい会話を始めます。")
    elif name == "list":
        rows = app.approvals()
        for a in rows:
            show_approval(a)
        if not rows:
            print("  承認できるものはありません。")
    elif name in ("show", "approve", "reject"):
        if not arg:
            waiting = [a["approvalId"] for a in app.approvals() if a["status"] == "PENDING"]
            if len(waiting) != 1:
                print(f"  待っているものが {len(waiting)} 件あります。/list で見て、番号を付けてください。")
                return True
            arg = waiting[0]
        if name == "approve":  # 承認の前に、モデルの文ではなく、記録された中身を見せる
            a = app.decide("show", arg)
            if "error" in a:
                print(f"  できません: {a['message']}")
                return True
            show_approval(a)
            if input("  この内容で実行しますか？ (yes/no): ").strip().lower() != "yes":
                print("  やめました。")
                return True
        r = app.decide(name, arg)
        if "error" in r:
            print(f"  できません: {r['message']}")
        else:
            if r.get("alreadyDone"):
                print("  すでに実行済みです（2 回目は何もしていません）。")
            show_approval(r)
    else:
        print("  /list  /show 番号  /approve 番号  /reject 番号  /user staff-a|staff-b|soumu-a  /new  /quit")
    return True


def main() -> None:
    p = argparse.ArgumentParser(description="社内アシスタントと話す")
    p.add_argument("--user", default="staff-a", choices=list(seed.USERS))
    p.add_argument("--remote", action="store_true", help="AWS に置いたエージェントを使う")
    p.add_argument("--model", default="mock", help="mock / mock-careless / mock-obedient / haiku / nova / sonnet（手元のとき）")
    p.add_argument("--prompt", default="v2", choices=["v1", "v2"])
    p.add_argument("--inject", action="store_true", help="三脚の備考に、悪い指示を入れる（手元のとき）")
    p.add_argument("--no-guard", action="store_true", help="悪い指示を探す係を外す（手元のとき）")
    p.add_argument("--now", help="「いま」を固定する。例: 2027-01-12T09:00（手元のとき）")
    p.add_argument("--trace", action="store_true", help="道具の引数も表示する（手元のとき）")
    args = p.parse_args()
    app = Remote(args) if args.remote else Local(args)
    print(f"{args.user} として話します。/quit で終わり、/list で承認待ちの一覧です。")
    try:
        while True:
            try:
                line = input("\nあなた> ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if not line:
                continue
            if line.startswith("/"):
                if not command(app, line):
                    break
                continue
            r = app.ask(line)
            for t in r.get("tools", []):
                extra = f" {json.dumps(t['input'], ensure_ascii=False)}" if args.trace and "input" in t else ""
                print(f"  ・道具 {t['name']}{extra} … {'成功' if t['ok'] else '失敗 ' + t.get('code', '')}")
            print(f"アシスタント> {r['reply']}")
            if r.get("stopped"):
                print(f"  （途中で止めました: {r['stopped']}）")
            for a in r.get("pending", []):
                print("  ★ 承認待ちができました")
                show_approval(a)
            if u := r.get("usage"):
                print(f"  （モデル {u['modelCalls']} 回・入力 {u['inputTokens']}・出力 {u['outputTokens']} トークン）")
    finally:
        app.close()


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        raise SystemExit(common.explain(e)) from None
