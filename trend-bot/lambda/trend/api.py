"""トレンドページ用 API: GET /trends?hours=24&source=all

OpenSearch の「集計 (aggregation)」で、次の 4 つを 1 回のリクエストでまとめて計算する。
  - keywords : よく出てくるキーフレーズ 上位 20（terms 集計）
  - sentiment: 感情ごとの件数（terms 集計）
  - timeline : 時間ごと・感情ごとの件数（date_histogram 集計 + terms 集計）
  - negative : 最近のネガティブな投稿 5 件（filter 集計 + top_hits）
"""

import json

import os_client

MAX_HOURS = 24 * 7


def handler(event, context):
    params = event.get("queryStringParameters") or {}
    try:
        hours = min(max(int(params.get("hours", "24")), 1), MAX_HOURS)
    except ValueError:
        return response(400, {"message": "hours には数値を指定してください"})
    source = params.get("source", "all")

    # collectedAt（ボットが集めた時刻）で期間を絞る
    filters = [{"range": {"collectedAt": {"gte": f"now-{hours}h"}}}]
    if source != "all":
        filters.append({"term": {"source": source}})

    query = {
        "size": 0,  # 投稿そのものは返さず、集計結果だけを返す
        "query": {"bool": {"filter": filters}},
        "aggs": {
            "keywords": {"terms": {"field": "keyPhrases", "size": 20}},
            "sentiment": {"terms": {"field": "sentiment", "size": 4}},
            "sources": {"terms": {"field": "source", "size": 10}},
            "timeline": {
                "date_histogram": {
                    "field": "collectedAt",
                    "fixed_interval": "1h" if hours <= 24 else "6h",
                    "time_zone": "Asia/Tokyo",
                    "min_doc_count": 0,
                },
                "aggs": {"sentiment": {"terms": {"field": "sentiment", "size": 4}}},
            },
            "negative": {
                "filter": {"term": {"sentiment": "NEGATIVE"}},
                "aggs": {
                    "latest": {
                        "top_hits": {
                            "size": 5,
                            "sort": [{"collectedAt": {"order": "desc"}}],
                            "_source": ["text", "source", "url", "publishedAt", "collectedAt", "sentimentScore"],
                        }
                    }
                },
            },
        },
    }

    try:
        result = os_client.request("POST", f"/{os_client.INDEX_NAME}/_search", query)
    except os_client.OpenSearchError as err:
        if err.status == 404:  # まだ 1 件もデータが無い（インデックスが無い）
            return response(200, empty_result(hours, source))
        raise

    aggs = result["aggregations"]
    return response(
        200,
        {
            "hours": hours,
            "source": source,
            "total": result["hits"]["total"]["value"],
            "keywords": buckets(aggs["keywords"]),
            "sentiment": buckets(aggs["sentiment"]),
            "sources": buckets(aggs["sources"]),
            "timeline": [
                {"time": b["key_as_string"], "count": b["doc_count"], "sentiment": buckets(b["sentiment"])}
                for b in aggs["timeline"]["buckets"]
            ],
            "negative": [h["_source"] for h in aggs["negative"]["latest"]["hits"]["hits"]],
        },
    )


def buckets(agg):
    return [{"key": b["key"], "count": b["doc_count"]} for b in agg["buckets"]]


def empty_result(hours, source):
    return {"hours": hours, "source": source, "total": 0, "keywords": [], "sentiment": [],
            "sources": [], "timeline": [], "negative": []}


def response(status, body):
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json; charset=utf-8"},
        "body": json.dumps(body, ensure_ascii=False),
    }
