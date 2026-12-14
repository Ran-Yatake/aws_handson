"""Bedrock を呼び出す部分（検索・回答生成・ガードレール）

3 つの方法を用意しています（05 章で比べます）。
  - retrieve()              : Retrieve API。ナレッジベースを「検索するだけ」
  - answer_with_converse()  : Retrieve の結果を自前のプロンプトに入れて Converse API で回答（アプリの既定）
  - retrieve_and_generate() : RetrieveAndGenerate API。検索と回答をまとめて Bedrock に任せる
"""

import json
import os
import re

import boto3
from botocore.config import Config

import prompt

KNOWLEDGE_BASE_ID = os.environ.get("KNOWLEDGE_BASE_ID", "")
MODEL_ID = os.environ.get("MODEL_ID", "")
MODEL_ARN = os.environ.get("MODEL_ARN", "")
ADDITIONAL_MODEL_FIELDS = json.loads(os.environ.get("ADDITIONAL_MODEL_FIELDS") or "{}")
NUMBER_OF_RESULTS = int(os.environ.get("NUMBER_OF_RESULTS", "5"))
GUARDRAIL_ID = os.environ.get("GUARDRAIL_ID", "")
GUARDRAIL_VERSION = os.environ.get("GUARDRAIL_VERSION", "DRAFT")
MAX_TOKENS = 1024  # 出力の上限は必ず明示する（未指定だと上限いっぱいの枠が予約される）

_retry = Config(retries={"max_attempts": 3, "mode": "adaptive"})
agent_runtime = boto3.client("bedrock-agent-runtime", config=_retry)
runtime = boto3.client("bedrock-runtime", config=_retry)


# ------------------------------------------------------------
# 1. Retrieve: 検索だけ
# ------------------------------------------------------------
def retrieve(question, department=None):
    config = {"vectorSearchConfiguration": {"numberOfResults": NUMBER_OF_RESULTS}}
    if department:
        # メタデータフィルタ: department が一致する手順書のチャンクだけを検索する
        config["vectorSearchConfiguration"]["filter"] = {
            "equals": {"key": "department", "value": department}
        }
    res = agent_runtime.retrieve(
        knowledgeBaseId=KNOWLEDGE_BASE_ID,
        retrievalQuery={"text": question},
        retrievalConfiguration=config,
    )
    return [to_source(r, i) for i, r in enumerate(res.get("retrievalResults", []), start=1)]


def to_source(result, number):
    """検索結果 1 件を、画面に表示しやすい形にそろえる"""
    metadata = result.get("metadata") or {}
    uri = (result.get("location") or {}).get("s3Location", {}).get("uri") \
        or metadata.get("x-amz-bedrock-kb-source-uri", "")
    return {
        "number": number,
        "text": (result.get("content") or {}).get("text", ""),
        "score": result.get("score"),
        "file": uri.rsplit("/", 1)[-1],
        "uri": uri,
        "title": metadata.get("title", ""),
        "department": metadata.get("department", ""),
        "category": metadata.get("category", ""),
        "revisedOn": metadata.get("revised_on"),
    }


# ------------------------------------------------------------
# 2. Retrieve → 自前のプロンプト → Converse（アプリの既定）
# ------------------------------------------------------------
def answer_with_converse(question, sources, use_guardrail=True):
    manuals = prompt.format_manuals(sources)

    if use_guardrail:
        # guardContent で囲んだ部分だけがガードレールの評価対象になる。
        #   grounding_source: 根拠（手順書の抜粋）。回答がこれに裏付けられているかをチェックする
        #   query           : 質問。回答が質問に関係しているかのチェックと、禁止トピック等のチェックに使う
        content = [
            {"guardContent": {"text": {"text": manuals, "qualifiers": ["grounding_source"]}}},
            {"text": prompt.QUESTION_INSTRUCTION},
            {"guardContent": {"text": {"text": question, "qualifiers": ["query", "guard_content"]}}},
        ]
    else:
        content = [{"text": f"{manuals}\n\n{prompt.QUESTION_INSTRUCTION}\n\n{question}"}]

    request = {
        "modelId": MODEL_ID,
        "system": [{"text": prompt.SYSTEM_PROMPT}],
        "messages": [{"role": "user", "content": content}],
        "inferenceConfig": {"maxTokens": MAX_TOKENS},
    }
    if ADDITIONAL_MODEL_FIELDS:
        request["additionalModelRequestFields"] = ADDITIONAL_MODEL_FIELDS
    if use_guardrail:
        # 学習用に trace を有効にして「なぜ止められたか」を見られるようにしている。
        # trace には検出された個人情報そのものが入るので、本番では disabled にするかログに残さないこと
        request["guardrailConfig"] = {
            "guardrailIdentifier": GUARDRAIL_ID,
            "guardrailVersion": GUARDRAIL_VERSION,
            "trace": "enabled",
        }

    res = runtime.converse(**request)
    # 思考ブロックなどを除き、テキストだけをつなげる
    blocks = res["output"]["message"]["content"]
    answer = "".join(b["text"] for b in blocks if "text" in b).strip()
    stop_reason = res.get("stopReason")
    return {
        "answer": answer,
        "citedNumbers": cited_numbers(answer),
        "stopReason": stop_reason,
        "guardrail": summarize_guardrail_trace(res.get("trace"), stop_reason == "guardrail_intervened"),
        "usage": res.get("usage", {}),
    }


def cited_numbers(answer):
    """回答の中の [1] [2] などの番号を取り出す"""
    return sorted({int(n) for n in re.findall(r"\[(\d+)\]", answer)})


def summarize_guardrail_trace(trace, intervened):
    """ガードレールの trace から「どのポリシーが反応したか」だけを取り出す。
    trace の match（検出した文字列そのもの）は個人情報を含むことがあるので返さない"""
    findings = []
    guardrail = (trace or {}).get("guardrail") or {}
    stages = [("input", a) for a in (guardrail.get("inputAssessment") or {}).values()]
    for items in (guardrail.get("outputAssessments") or {}).values():
        stages += [("output", a) for a in items]

    for stage, a in stages:
        for t in (a.get("topicPolicy") or {}).get("topics", []):
            findings.append({"stage": stage, "policy": "禁止トピック", "name": t.get("name"), "action": t.get("action")})
        for f in (a.get("contentPolicy") or {}).get("filters", []):
            findings.append({"stage": stage, "policy": "コンテンツフィルタ", "name": f.get("type"), "action": f.get("action")})
        sip = a.get("sensitiveInformationPolicy") or {}
        for p in sip.get("piiEntities", []):
            findings.append({"stage": stage, "policy": "個人情報", "name": p.get("type"), "action": p.get("action")})
        for r in sip.get("regexes", []):
            findings.append({"stage": stage, "policy": "個人情報（正規表現）", "name": r.get("name"), "action": r.get("action")})
        for g in (a.get("contextualGroundingPolicy") or {}).get("filters", []):
            findings.append({
                "stage": stage, "policy": "グラウンディング", "name": g.get("type"),
                "action": g.get("action"), "score": g.get("score"), "threshold": g.get("threshold"),
            })
    # 反応しなかった項目（action が NONE）は省く
    findings = [f for f in findings if f.get("action") not in (None, "NONE")]
    return {"intervened": intervened, "findings": findings}


# ------------------------------------------------------------
# 3. RetrieveAndGenerate: 検索と回答をまとめて任せる
# ------------------------------------------------------------
def retrieve_and_generate(question, department=None, use_guardrail=True):
    retrieval = {"vectorSearchConfiguration": {"numberOfResults": NUMBER_OF_RESULTS}}
    if department:
        retrieval["vectorSearchConfiguration"]["filter"] = {"equals": {"key": "department", "value": department}}

    generation = {"inferenceConfig": {"textInferenceConfig": {"maxTokens": MAX_TOKENS}}}
    if ADDITIONAL_MODEL_FIELDS:
        generation["additionalModelRequestFields"] = ADDITIONAL_MODEL_FIELDS
    if use_guardrail:
        generation["guardrailConfiguration"] = {"guardrailId": GUARDRAIL_ID, "guardrailVersion": GUARDRAIL_VERSION}

    res = agent_runtime.retrieve_and_generate(
        input={"text": question},
        retrieveAndGenerateConfiguration={
            "type": "KNOWLEDGE_BASE",
            "knowledgeBaseConfiguration": {
                "knowledgeBaseId": KNOWLEDGE_BASE_ID,
                "modelArn": MODEL_ARN,  # 推論プロファイルの ARN を指定する
                "retrievalConfiguration": retrieval,
                "generationConfiguration": generation,
            },
        },
    )

    # citations: 「回答のこの部分は、この参照（チャンク）にもとづく」という対応表
    sources, keys, cited = [], {}, set()
    for citation in res.get("citations", []):
        for ref in citation.get("retrievedReferences", []):
            key = ((ref.get("location") or {}).get("s3Location", {}).get("uri", ""),
                   (ref.get("content") or {}).get("text", "")[:80])
            if key not in keys:
                keys[key] = len(sources) + 1
                sources.append(to_source(ref, keys[key]))
            cited.add(keys[key])

    intervened = res.get("guardrailAction") == "INTERVENED"
    return {
        "answer": res.get("output", {}).get("text", ""),
        "sources": sources,
        "citedNumbers": sorted(cited),
        "stopReason": "guardrail_intervened" if intervened else "end_turn",
        "guardrail": {"intervened": intervened, "findings": []},
    }
