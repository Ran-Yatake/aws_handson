"""記録（1 回の頼みごとにつき 1 行の JSON）。

残すもの  ：回数・時間・トークン・道具の名前・失敗の種類・利用者の代わりの ID
残さないもの：頼みごとの文・答えの文・道具の引数・用件・名前・トークン（認証）
"""
import json

from .models import cost_usd


def write_turn(session, result, model_id: str) -> None:
    print(json.dumps({
        "type": "agent_turn",
        "user": session.user.log_id,
        "modelId": model_id,
        "stopped": result.stopped or "none",
        "tools": [{"name": t["name"], "ok": t["ok"], "code": t["code"]} for t in result.tool_calls],
        "approvals": [a["approvalId"] for a in result.pending],
        "modelCalls": result.model_calls,
        "inputTokens": result.input_tokens,
        "outputTokens": result.output_tokens,
        "estimatedUsd": round(cost_usd(model_id, result.input_tokens, result.output_tokens), 6),
        "seconds": result.seconds,
    }, ensure_ascii=False), flush=True)
