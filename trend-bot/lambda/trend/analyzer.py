"""Kinesis から届いた投稿を Amazon Comprehend で分析し、OpenSearch に保存する。

処理の流れ（1 回の呼び出しで最大 100 件のレコードがまとめて届く）:
  1. base64 をデコードして JSON に戻す
  2. OpenSearch の _mget で「分析済み」の投稿を調べてスキップする（Comprehend の料金を節約）
  3. 言語ごとにグループ分けする（Comprehend は 1 回の呼び出しで 1 言語）
  4. Comprehend の Batch API を 25 件ずつ呼ぶ（感情分析 + キーフレーズ抽出）
  5. OpenSearch の _bulk でまとめて保存する（_id = 投稿 id なので、何度保存しても 1 件 = 冪等）
"""

import base64
import json
from datetime import datetime, timezone

import boto3

import os_client

# Comprehend の感情分析・キーフレーズ抽出が対応している言語
SUPPORTED_LANGUAGES = {"ar", "de", "en", "es", "fr", "hi", "it", "ja", "ko", "pt", "zh", "zh-TW"}
COMPREHEND_BATCH_SIZE = 25  # Batch API は 1 回 25 件まで
MAX_TEXT_BYTES = 4500  # 1 件 5,000 バイトまでなので余裕を持たせる
ENGLISH_ARTICLES = ("the ", "a ", "an ")

comprehend = boto3.client("comprehend")
index_ready = False


def handler(event, context):
    global index_ready
    if not index_ready:
        os_client.ensure_index()
        index_ready = True

    # 1. デコード（同じバッチ内の重複も取り除く）
    posts = {}
    for record in event.get("Records", []):
        post = json.loads(base64.b64decode(record["kinesis"]["data"]))
        posts[post["id"]] = post
    print(f"受信: {len(event.get('Records', []))} 件")

    # 2. 分析済みをスキップ
    new_posts = skip_analyzed(list(posts.values()))
    print(f"未分析: {len(new_posts)} 件")
    if not new_posts:
        return {"indexed": 0}

    # 3〜4. 言語ごとに Comprehend で分析
    by_lang = {}
    for post in new_posts:
        by_lang.setdefault(post.get("lang", "en"), []).append(post)
    for lang, group in by_lang.items():
        if lang in SUPPORTED_LANGUAGES:
            analyze(group, lang)
        else:
            print(f"{lang} は分析対象外のため、分析せずに保存します（{len(group)} 件）")

    # 5. 保存
    bulk_index(new_posts)
    return {"indexed": len(new_posts)}


def skip_analyzed(posts):
    result = os_client.request("POST", f"/{os_client.INDEX_NAME}/_mget", {"ids": [p["id"] for p in posts]})
    analyzed = {doc["_id"] for doc in result.get("docs", []) if doc.get("found")}
    return [p for p in posts if p["id"] not in analyzed]


def truncate(text):
    """UTF-8 で MAX_TEXT_BYTES バイトに収まるように切り詰める（日本語は 1 文字 3 バイト）。"""
    return text.encode("utf-8")[:MAX_TEXT_BYTES].decode("utf-8", "ignore")


def analyze(posts, lang):
    for i in range(0, len(posts), COMPREHEND_BATCH_SIZE):
        chunk = posts[i : i + COMPREHEND_BATCH_SIZE]
        texts = [truncate(p["text"]) for p in chunk]

        sentiment = comprehend.batch_detect_sentiment(TextList=texts, LanguageCode=lang)
        for r in sentiment["ResultList"]:
            post = chunk[r["Index"]]
            score = r["SentimentScore"]
            post["sentiment"] = r["Sentiment"]  # POSITIVE / NEGATIVE / NEUTRAL / MIXED
            post["sentimentScore"] = {
                "positive": round(score["Positive"], 4),
                "negative": round(score["Negative"], 4),
                "neutral": round(score["Neutral"], 4),
                "mixed": round(score["Mixed"], 4),
            }

        phrases = comprehend.batch_detect_key_phrases(TextList=texts, LanguageCode=lang)
        for r in phrases["ResultList"]:
            chunk[r["Index"]]["keyPhrases"] = clean_phrases(r["KeyPhrases"], lang)

        for err in sentiment["ErrorList"] + phrases["ErrorList"]:
            print(f"! Comprehend のエラー: {chunk[err['Index']]['id']} {err['ErrorMessage']}")


def clean_phrases(key_phrases, lang):
    """集計しやすいようにキーフレーズを整える（スコア順・重複なし・最大 10 個）。"""
    result = []
    for kp in sorted(key_phrases, key=lambda k: k["Score"], reverse=True):
        text = kp["Text"].strip()
        if lang == "en":
            text = text.lower()
            for article in ENGLISH_ARTICLES:
                if text.startswith(article):
                    text = text[len(article):]
        if len(text) < 2 or text.isdigit() or text in result:
            continue
        result.append(text)
        if len(result) == 10:
            break
    return result


def bulk_index(posts):
    now = datetime.now(timezone.utc).isoformat()
    lines = []
    for post in posts:
        post["analyzedAt"] = now
        lines.append(json.dumps({"index": {"_index": os_client.INDEX_NAME, "_id": post["id"]}}))
        lines.append(json.dumps(post, ensure_ascii=False))
    result = os_client.request("POST", "/_bulk", ndjson="\n".join(lines) + "\n")
    if result.get("errors"):
        failed = [item["index"] for item in result["items"] if item["index"].get("error")]
        raise RuntimeError(f"{len(failed)} 件の保存に失敗しました: {failed[:3]}")
    print(f"OpenSearch に {len(posts)} 件保存しました")
