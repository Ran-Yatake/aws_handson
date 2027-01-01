"""AgentCore Runtime の中で動く入口。

Runtime との約束は 2 つだけです（標準ライブラリだけで書けます）。
  GET  /ping         → {"status": "Healthy"}
  POST /invocations  → 頼みごとを受け取り、答えを JSON で返す
"""
import json
import os
import threading
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from facility import loop
from facility.approvals import JST, public
from facility.identity import AuthError, user_from_bearer
from facility.logs import write_turn

SESSION_HEADER = "X-Amzn-Bedrock-AgentCore-Runtime-Session-Id"


class App:
    def __init__(self, store, model, model_id: str, guard, prompt_version: str = "v2"):
        self.store, self.model, self.model_id, self.guard = store, model, model_id, guard
        self.prompt_version = prompt_version
        self.sessions, self.lock = {}, threading.Lock()

    def invoke(self, body, headers) -> dict:
        """失敗も 200 で返す。4xx や 5xx を返すと、Runtime が 424 に変えてしまい、理由が利用者に届かない"""
        try:
            user = user_from_bearer(headers.get("Authorization") or "")
        except AuthError:
            return {"error": "UNAUTHORIZED", "reply": "もう一度サインインしてください。"}
        prompt = body.get("prompt") if isinstance(body, dict) else None
        if not isinstance(prompt, str) or not prompt.strip():
            # 文字列だけを受け付ける。履歴や toolUse の形のデータを、外から入れさせない
            return {"error": "INVALID_INPUT", "reply": "頼みごとを文字で書いてください。"}

        now = datetime.now(JST)
        with self.lock:  # 同じ会話の頼みごとは、1 つずつ順番に
            sid = headers.get(SESSION_HEADER) or "local"
            session = self.sessions.get(sid)
            if session is None:
                session = self.sessions[sid] = loop.new_session(user, now, self.prompt_version)
            if session.user.sub != user.sub:
                return {"error": "FORBIDDEN", "reply": "この会話は使えません。新しい会話を始めてください。"}
            r = loop.run_turn(self.model, self.model_id, self.store, session, prompt, now, self.guard, write_turn)
        return {
            "reply": r.reply,
            "stopped": r.stopped,
            "tools": [{"name": t["name"], "ok": t["ok"]} for t in r.tool_calls],
            "pending": [public(a, now) for a in r.pending],
            "usage": {"modelCalls": r.model_calls, "inputTokens": r.input_tokens, "outputTokens": r.output_tokens},
        }


def make_server(app: App, host: str = "0.0.0.0", port: int = 8080) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def _send(self, status: int, data: dict) -> None:
            raw = json.dumps(data, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            self._send(200, {"status": "Healthy"}) if self.path == "/ping" else self._send(404, {"error": "NOT_FOUND"})

        def do_POST(self):
            if self.path != "/invocations":
                return self._send(404, {"error": "NOT_FOUND"})
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)))
            except ValueError:
                body = None
            try:
                self._send(200, app.invoke(body, self.headers))
            except Exception as e:  # 中身は利用者に見せず、種類だけを記録する
                print(json.dumps({"type": "agent_error", "error": type(e).__name__}), flush=True)
                self._send(200, {"error": "INTERNAL", "reply": "エラーが起きました。少し待ってから、もう一度頼んでください。"})

        def log_message(self, *args):  # 既定のアクセスログは出さない
            pass

    return ThreadingHTTPServer((host, port), Handler)


def app_from_env() -> App:
    import boto3

    from facility.guard import BedrockGuard
    from facility.models import bedrock_client
    from facility.store import DynamoStore

    env, session = os.environ, boto3.Session(region_name=os.environ["APP_REGION"])
    client = bedrock_client(session)
    return App(
        DynamoStore(env["DATA_TABLE"], env["APPROVALS_TABLE"], env["USAGE_TABLE"], session),
        client, env["MODEL_ID"],
        BedrockGuard(client, env["GUARDRAIL_ID"], env["GUARDRAIL_VERSION"]) if env.get("GUARDRAIL_ID") else None,
        env.get("PROMPT_VERSION", "v2"),
    )


class LazyApp:
    """最初の頼みごとが来たときに、準備をする。

    Runtime は、起動した直後の状態を写し取って、すべての会話で使い回す。
    認証情報や時刻や乱数を起動のときに作ると、全員が同じものを使うことになるので、あとで作る。
    """

    def __init__(self):
        self.app, self.lock = None, threading.Lock()

    def invoke(self, body, headers) -> dict:
        with self.lock:
            self.app = self.app or app_from_env()
        return self.app.invoke(body, headers)


if __name__ == "__main__":
    make_server(LazyApp()).serve_forever()
