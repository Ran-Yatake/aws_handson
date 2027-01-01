"""みかづき書店「おすすめ本」API の本体です。

API Gateway（HTTP API）から呼ばれます。どの道（ルート）で呼ばれたかは
event["routeKey"] に入っています。この関数は、読むだけで、書き込みはしません。
"""
import html
import json
import os
import random

import boto3
from botocore.config import Config

# ① 名前は、CDK が環境変数に入れてくれます（コードに直接書きません）
TABLE_NAME = os.environ["TABLE_NAME"]
COVERS_BUCKET = os.environ["COVERS_BUCKET"]
STAGE_LABEL = os.environ.get("STAGE_LABEL", "practice")

STORE_NAME = "みかづき書店"
MESSAGE = "今夜のおともに、1 冊いかがですか。"

table = boto3.resource("dynamodb").Table(TABLE_NAME)
s3 = boto3.client(
    "s3",
    config=Config(signature_version="s3v4", s3={"addressing_style": "virtual"}),
)


def to_public(item):
    """DynamoDB の項目を、返してよい形に直します。"""
    return {
        "bookId": item["bookId"],
        "title": item.get("title", ""),
        "author": item.get("author", ""),
        "genre": item.get("genre", ""),
        "price": int(item.get("price", 0)),  # Decimal のままでは JSON にできません
        "comment": item.get("comment", ""),
        "cover": item.get("cover", ""),
    }


def list_books():
    """本を全部読みます（数冊だけなので Scan で足ります）。"""
    items = table.scan(Limit=50)["Items"]
    return sorted((to_public(item) for item in items), key=lambda book: book["bookId"])


def get_book(book_id):
    item = table.get_item(Key={"bookId": book_id}).get("Item")
    return to_public(item) if item else None


def cover_url(book):
    """非公開のバケットの画像を、5 分だけ見られる URL（署名付き URL）を作ります。"""
    if not book["cover"]:
        return ""
    return s3.generate_presigned_url(
        "get_object",
        Params={"Bucket": COVERS_BUCKET, "Key": book["cover"]},
        ExpiresIn=300,
    )


def json_response(status, body):
    return {
        "statusCode": status,
        "headers": {"content-type": "application/json; charset=utf-8"},
        "body": json.dumps(body, ensure_ascii=False),
    }


def page(books):
    """ブラウザで見るためのページを作ります。"""
    cards = []
    for book in books:
        # 画面に出す文字は、必ず html.escape を通します（タグとして動かさないため）
        cards.append(
            '<li><img src="{src}" alt="" width="120" height="170">'
            "<div><h2>{title}</h2><p>{author} ／ {genre} ／ {price:,} 円</p>"
            "<p>{comment}</p></div></li>".format(
                src=html.escape(cover_url(book), quote=True),
                title=html.escape(book["title"]),
                author=html.escape(book["author"]),
                genre=html.escape(book["genre"]),
                price=book["price"],
                comment=html.escape(book["comment"]),
            )
        )
    empty = "<p>まだ本がありません。tools/books.py で本を入れてください。</p>"
    body = "<ul>" + "".join(cards) + "</ul>" if cards else empty
    return (
        '<!doctype html><html lang="ja"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{STORE_NAME}</title><style>"
        "body{font-family:sans-serif;max-width:720px;margin:2rem auto;padding:0 1rem;color:#1f2937}"
        "ul{list-style:none;padding:0}li{display:flex;gap:1rem;margin:1rem 0;padding:1rem;"
        "border:1px solid #d1d5db;border-radius:8px}h2{margin:.2rem 0;font-size:1.2rem}"
        ".stage{background:#e0e7ff;border-radius:4px;padding:.1rem .5rem;font-size:.9rem}"
        f"</style></head><body><h1>{STORE_NAME}</h1><p>{MESSAGE}</p>"
        f'<p>環境：<span class="stage">{html.escape(STAGE_LABEL)}</span></p>{body}</body></html>'
    )


def handler(event, context):
    # ② ルートごとに、することを分けます
    route = event.get("routeKey", "")
    print(json.dumps({"route": route, "stage": STAGE_LABEL}))

    if route == "GET /":
        return {
            "statusCode": 200,
            "headers": {"content-type": "text/html; charset=utf-8"},
            "body": page(list_books()),
        }
    if route == "GET /books":
        return json_response(200, {"books": list_books()})
    if route == "GET /books/{bookId}":
        book = get_book(event["pathParameters"]["bookId"])
        if book is None:
            return json_response(404, {"message": "その本は見つかりませんでした"})
        return json_response(200, book)
    if route == "GET /recommend":
        books = list_books()
        if not books:
            return json_response(404, {"message": "まだ本がありません"})
        return json_response(200, random.choice(books))
    return json_response(404, {"message": "その道はありません"})
