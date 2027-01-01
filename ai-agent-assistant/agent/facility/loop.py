"""道具を使うくり返し（エージェントの本体）。

  モデルを呼ぶ → 道具を使いたいと言われたら、実行して結果を返す → またモデルを呼ぶ → …
"""
import json
import time
from dataclasses import dataclass, field
from datetime import datetime

from . import prompts, settings
from .guard import GuardError
from .identity import User
from .tools import TOOL_SPECS, Toolbox

STOP_TEXT = {
    "INPUT_TOO_LONG": f"文が長すぎます。{settings.MAX_INPUT_CHARS} 文字以内にしてください。",
    "INPUT_BLOCKED": "この頼みごとは受け付けられません。会議室か備品のことを、ふつうの文で書いてください。",
    "GUARD_UNAVAILABLE": "安全の確認ができませんでした。少し待ってから、もう一度頼んでください。",
    "DAILY_LIMIT": "今日使える量を超えました。明日、もう一度頼んでください。",
    "TOO_MANY_STEPS": "手順が多くなりすぎたので、止めました。頼みごとを分けてください。",
    "TIMEOUT": "時間がかかりすぎたので、止めました。もう一度頼んでください。",
    "MODEL_STOPPED": "答えを最後まで作れませんでした。言い方を変えて、もう一度頼んでください。",
    "MODEL_ERROR": "モデルを呼べませんでした。少し待ってから、もう一度頼んでください。",
}


@dataclass
class Session:
    """1 つの会話。system は会話の途中で変えない"""

    user: User
    system: str
    messages: list = field(default_factory=list)


@dataclass
class Result:
    reply: str
    stopped: str = ""  # 途中で止めたときの理由
    tool_calls: list = field(default_factory=list)  # [{"name", "input", "ok", "code"}]
    pending: list = field(default_factory=list)  # この回に作った承認待ち
    model_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    seconds: float = 0.0


def new_session(user: User, now: datetime, prompt_version: str = "v2") -> Session:
    return Session(user=user, system=prompts.build(prompt_version, now))


def run_turn(model, model_id: str, store, session: Session, text: str, now: datetime, guard=None, log=None) -> Result:
    """利用者の 1 回の頼みごとに答える。"""
    started, user = time.monotonic(), session.user
    result, day = Result(reply=""), now.date().isoformat()
    box = Toolbox(store, user, now, guard)
    keep = len(session.messages)  # 途中で止めたら、ここまで戻す

    def finish(reply: str, stopped: str = "") -> Result:
        if stopped:
            del session.messages[keep:]  # 中途半端な履歴を残すと、次の呼び出しがエラーになる
        result.reply, result.stopped, result.pending = reply, stopped, box.created
        result.seconds = round(time.monotonic() - started, 2)
        if log:
            log(session, result, model_id)
        return result

    def stop(reason: str) -> Result:
        reply = STOP_TEXT[reason]
        if box.created:
            reply += "ここまでに作った承認待ちは残っています。一覧で確かめてください。"
        return finish(reply, reason)

    # ① 入口で確かめる（モデルを呼ぶ前）
    if len(text) > settings.MAX_INPUT_CHARS:
        return stop("INPUT_TOO_LONG")
    if store.get_usage(user.sub, day) >= settings.DAILY_TOKENS:
        return stop("DAILY_LIMIT")
    try:
        if guard and guard.is_bad(text):
            return stop("INPUT_BLOCKED")
    except GuardError:
        return stop("GUARD_UNAVAILABLE")

    session.messages.append({"role": "user", "content": [{"text": text}]})
    while True:
        # ② 回数と時間の上限
        if result.model_calls >= settings.MAX_MODEL_CALLS:
            return stop("TOO_MANY_STEPS")
        if time.monotonic() - started > settings.DEADLINE_SECONDS:
            return stop("TIMEOUT")

        # ③ モデルを呼ぶ（履歴・道具の説明を、毎回すべて送る）
        try:
            response = model.converse(
                modelId=model_id,
                system=[{"text": session.system}],
                messages=session.messages,
                toolConfig={"tools": TOOL_SPECS},
                inferenceConfig={"maxTokens": settings.MAX_OUTPUT_TOKENS},
            )
        except Exception as e:
            print(json.dumps({"type": "model_error", "error": type(e).__name__, "modelId": model_id}), flush=True)
            return stop("MODEL_ERROR")
        result.model_calls += 1
        result.input_tokens += response["usage"]["inputTokens"]
        result.output_tokens += response["usage"]["outputTokens"]
        used_today = store.add_usage(user.sub, day, response["usage"]["inputTokens"] + response["usage"]["outputTokens"])

        # ④ 返事は、1 文字も変えずに履歴へ入れる（考えた過程のブロックも、そのまま返す決まり）
        message = response["output"]["message"]
        session.messages.append(message)
        if response["stopReason"] == "end_turn":
            return finish("".join(c["text"] for c in message["content"] if "text" in c))
        if response["stopReason"] != "tool_use":
            return stop("MODEL_STOPPED")
        if used_today >= settings.DAILY_TOKENS:
            return stop("DAILY_LIMIT")

        # ⑤ 頼まれた道具を、すべて実行する（1 回の返事に、2 つ以上入っていることもある）
        calls = [c["toolUse"] for c in message["content"] if "toolUse" in c]
        if len(result.tool_calls) + len(calls) > settings.MAX_TOOL_CALLS:
            return stop("TOO_MANY_STEPS")
        blocks = []
        for call in calls:
            try:
                out = box.run(call["name"], call["input"])
            except GuardError:
                return stop("GUARD_UNAVAILABLE")
            result.tool_calls.append({"name": call["name"], "input": call["input"], "ok": out["ok"],
                                      "code": "" if out["ok"] else out["error"]["code"]})
            blocks.append({"toolResult": {"toolUseId": call["toolUseId"], "content": [{"json": out}],
                                          "status": "success" if out["ok"] else "error"}})
        # ⑥ 結果は、まとめて 1 つの user のメッセージで返す
        session.messages.append({"role": "user", "content": blocks})
