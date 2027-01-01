"""ひなた台市民センター「お知らせ掲示板」API の本体です。

API Gateway（HTTP API）から呼ばれます。Terraform 版と CDK 版の両方で、同じファイルを使います。
この関数は、読むだけで、書き込みはしません。
"""
import html
import json
import os

import boto3
from botocore.config import Config

# ① 名前は、Terraform（または CDK）が環境変数に入れてくれます
TABLE_NAME = os.environ["TABLE_NAME"]
FLYERS_BUCKET = os.environ["FLYERS_BUCKET"]
STAGE_LABEL = os.environ.get("STAGE_LABEL", "practice")

CENTER_NAME = "ひなた台市民センター"

table = boto3.resource("dynamodb").Table(TABLE_NAME)
s3 = boto3.client(
    "s3",
    config=Config(signature_version="s3v4", s3={"addressing_style": "virtual"}),
)


def to_public(item):
    """DynamoDB の項目から、外に出してよいものだけを取り出します。"""
    keys = ("noticeId", "title", "category", "publishedOn", "body", "flyer")
    return {key: str(item.get(key, "")) for key in keys}


def list_notices():
    """お知らせを全部読み、新しい順に並べます（数件だけなので Scan で足ります）。"""
    items = table.scan(Limit=50)["Items"]
    return sorted((to_public(i) for i in items), key=lambda n: n["publishedOn"], reverse=True)


def get_notice(notice_id):
    item = table.get_item(Key={"noticeId": notice_id}).get("Item")
    return to_public(item) if item else None


def flyer_url(notice):
    """非公開のバケットの画像を、5 分だけ見られる URL（署名付き URL）を作ります。"""
    if not notice["flyer"]:
        return ""
    return s3.generate_presigned_url(
        "get_object",
        Params={"Bucket": FLYERS_BUCKET, "Key": notice["flyer"]},
        ExpiresIn=300,
    )


def json_response(status, body):
    return {
        "statusCode": status,
        "headers": {"content-type": "application/json; charset=utf-8"},
        "body": json.dumps(body, ensure_ascii=False),
    }


def page(notices):
    """ブラウザで見るためのページを作ります。画面に出す文字は、必ず html.escape を通します。"""
    cards = []
    for notice in notices:
        url = flyer_url(notice)
        image = f'<img src="{html.escape(url, quote=True)}" alt="" width="150">' if url else ""
        cards.append(
            f"<li>{image}<div><p><b>{html.escape(notice['category'])}</b> "
            f"{html.escape(notice['publishedOn'])}</p><h2>{html.escape(notice['title'])}</h2>"
            f"<p>{html.escape(notice['body'])}</p></div></li>"
        )
    empty = "<p>まだお知らせがありません。tools/notices.py で入れてください。</p>"
    body = "<ul>" + "".join(cards) + "</ul>" if cards else empty
    return (
        '<!doctype html><html lang="ja"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{CENTER_NAME} お知らせ掲示板</title><style>"
        "body{font-family:sans-serif;max-width:760px;margin:2rem auto;padding:0 1rem;color:#1f2937}"
        "ul{list-style:none;padding:0}li{display:flex;gap:1rem;margin:1rem 0;padding:1rem;"
        "border:1px solid #d1d5db;border-radius:8px}h2{margin:.2rem 0;font-size:1.2rem}"
        ".stage{background:#ccfbf1;border-radius:4px;padding:.1rem .5rem}"
        f"</style></head><body><h1>{CENTER_NAME}</h1><p>お知らせ掲示板　"
        f'環境：<span class="stage">{html.escape(STAGE_LABEL)}</span></p>{body}</body></html>'
    )


def handler(event, context):
    # ② どの道（ルート）で呼ばれたかで、することを分けます
    route = event.get("routeKey", "")
    print(json.dumps({"route": route, "stage": STAGE_LABEL}))

    if route == "GET /":
        return {
            "statusCode": 200,
            "headers": {"content-type": "text/html; charset=utf-8"},
            "body": page(list_notices()),
        }
    if route == "GET /notices":
        return json_response(200, {"notices": list_notices()})
    if route == "GET /notices/{noticeId}":
        notice = get_notice(event["pathParameters"]["noticeId"])
        if notice is None:
            return json_response(404, {"message": "そのお知らせは見つかりませんでした"})
        return json_response(200, notice)
    return json_response(404, {"message": "その道はありません"})
