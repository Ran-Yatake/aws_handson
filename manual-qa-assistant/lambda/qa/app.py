"""Q&A API: POST /ask

リクエスト（JSON）:
  {
    "question": "出張の宿泊費の上限は？",   # 必須（500 文字まで）
    "mode": "app",                         # app（既定）/ rag / retrieve
    "department": "general-affairs",      # 省略可。手順書の部署で検索を絞り込む
    "guardrail": true                      # 省略可。false にするとガードレールを使わない
  }

mode の違い:
  app      : Retrieve で検索 → 自前のプロンプトで Converse API（出典の番号を必ず付けさせる）
  rag      : RetrieveAndGenerate API（検索と回答をまとめて Bedrock に任せる）
  retrieve : Retrieve API だけ（回答は作らず、見つかったチャンクを返す）
"""

import json
import time

from botocore.exceptions import ClientError

import rag

MODES = ("app", "rag", "retrieve")
MAX_QUESTION_LENGTH = 500


def handler(event, context):
    try:
        body = json.loads(event.get("body") or "{}")
    except json.JSONDecodeError:
        return response(400, {"message": "リクエストの本文が JSON ではありません"})

    question = str(body.get("question", "")).strip()
    mode = body.get("mode", "app")
    department = body.get("department") or None
    use_guardrail = body.get("guardrail", True) is not False

    if not question:
        return response(400, {"message": "question を入力してください"})
    if len(question) > MAX_QUESTION_LENGTH:
        return response(400, {"message": f"質問は {MAX_QUESTION_LENGTH} 文字以内にしてください"})
    if mode not in MODES:
        return response(400, {"message": f"mode は {', '.join(MODES)} のどれかにしてください"})

    started = time.time()
    try:
        result = ask(question, mode, department, use_guardrail)
    except ClientError as err:
        code = err.response["Error"]["Code"]
        message = err.response["Error"]["Message"]
        print(f"Bedrock error: {code}: {message}")
        return response(502, {"message": f"{code}: {message}", "hint": hint_for(code)})

    elapsed_ms = int((time.time() - started) * 1000)
    # 質問の本文は個人情報を含むことがあるのでログに残さない（件数や時間だけ）
    print(json.dumps({"mode": mode, "guardrail": use_guardrail, "sources": len(result["sources"]),
                      "intervened": result["guardrail"]["intervened"], "elapsedMs": elapsed_ms}))
    return response(200, {
        "mode": mode,
        "question": question,
        "model": rag.MODEL_ID,
        "guardrailVersion": rag.GUARDRAIL_VERSION if use_guardrail else None,
        "elapsedMs": elapsed_ms,
        **result,
    })


def ask(question, mode, department, use_guardrail):
    if mode == "retrieve":
        sources = rag.retrieve(question, department)
        return {"answer": "", "sources": sources, "citedNumbers": [], "stopReason": None,
                "guardrail": {"intervened": False, "findings": []}}

    if mode == "rag":
        return rag.retrieve_and_generate(question, department, use_guardrail)

    # mode == "app": ① 検索 → ② プロンプトを組み立てて回答
    sources = rag.retrieve(question, department)
    if not sources:
        return {"answer": "手順書には記載が見つかりませんでした。（検索結果が 0 件でした）",
                "sources": [], "citedNumbers": [], "stopReason": None,
                "guardrail": {"intervened": False, "findings": []}}
    result = rag.answer_with_converse(question, sources, use_guardrail)
    return {"sources": sources, **result}


def hint_for(code):
    """よくあるエラーの対処のヒント（09 章のトラブルシューティングも参照）"""
    return {
        "AccessDeniedException": "モデルの利用開始（02 章）が済んでいるか、Lambda のロールの権限を確認してください",
        "ResourceNotFoundException": "ナレッジベース ID・モデル ID・ガードレール ID が正しいか確認してください",
        "ValidationException": "モデル ID（推論プロファイル ID）や、cdk.json の generationAdditionalFields を確認してください",
        "ThrottlingException": "呼び出しが多すぎます。少し待ってから、もう一度試してください",
    }.get(code, "CloudWatch Logs のログ（/aws/lambda/manual-qa-assistant-qa）を確認してください")


def response(status, body):
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json; charset=utf-8"},
        "body": json.dumps(body, ensure_ascii=False, default=str),
    }
