"""架空の EC サイト「ほしぞら雑貨店」（API Gateway + Lambda で動く小さな Web サイト）。

ページを返すたびに、そのアクセスのログを 1 行作り、2 本の Firehose（Parquet 用・JSON 用）に送る。
ログの形は tools/generate_logs.py が作るものと同じ（source だけ "live"）。

本物の Web サーバー（nginx や ALB など）なら、アクセスログはサーバーが自動で書き出す。
この教材では、そのしくみを Lambda の中で小さく再現している。
"""

import html
import json
import os
import time
import uuid
from datetime import datetime, timedelta, timezone
from http.cookies import SimpleCookie

import boto3

JST = timezone(timedelta(hours=9))
STREAMS = [s for s in (os.environ.get("PARQUET_STREAM"), os.environ.get("JSON_STREAM")) if s]

firehose = boto3.client("firehose")

CATEGORIES = {
    "kitchen": "キッチン", "stationery": "文房具", "interior": "インテリア", "lighting": "あかり",
    "textile": "ファブリック", "garden": "ガーデン", "outdoor": "アウトドア", "gift": "ギフト",
}
PRODUCT_NAMES = ["ほしぞらマグ", "月あかりランプ", "流れ星ノート", "銀河ブランケット", "こもれび鉢", "夜空のキャンドル",
                 "北斗の小物入れ", "すばるペン", "天の川ランタン", "彗星ティーポット", "星座ポストカード", "夜ふかしクッション"]
BLOG_POSTS = {"winter-lights": "冬のあかりで部屋を変える", "tea-time-goods": "お茶の時間の道具たち",
              "desk-makeover": "机まわりの模様替え", "gift-guide-2026": "ギフトの選び方ガイド"}


def product_name(pid):
    n = int(pid[1:]) if pid[1:].isdigit() else 0
    return PRODUCT_NAMES[n % len(PRODUCT_NAMES)] + f"（{pid}）"


def route(method, path, query):
    """URL から、ページの種類・ステータスコード・本文を決める。"""
    parts = [p for p in path.split("/") if p]
    if method == "POST" and path == "/api/cart/items":
        return "api", 303, "", "/cart"  # カートに追加して、カートのページへ移動
    if path == "/":
        links = "".join(f'<li><a href="/category/{k}">{v}</a></li>' for k, v in CATEGORIES.items())
        posts = "".join(f'<li><a href="/blog/{k}">{v}</a></li>' for k, v in BLOG_POSTS.items())
        return "top", 200, f"<h2>カテゴリ</h2><ul>{links}</ul><h2>ブログ</h2><ul>{posts}</ul>", None
    if len(parts) == 2 and parts[0] == "category" and parts[1] in CATEGORIES:
        i = list(CATEGORIES).index(parts[1])
        items = "".join(
            f'<li><a href="/products/P{n:04d}">{product_name(f"P{n:04d}")}</a></li>' for n in range(i + 1, 121, 8)
        )
        return "category", 200, f"<h2>{CATEGORIES[parts[1]]}</h2><ul>{items}</ul>", None
    if len(parts) == 2 and parts[0] == "products" and parts[1].startswith("P") and parts[1][1:].isdigit() \
            and 1 <= int(parts[1][1:]) <= 120:
        pid = parts[1]
        body = (f"<h2>{product_name(pid)}</h2><p>手ざわりのよい、毎日使いたくなる雑貨です。</p>"
                f'<form method="post" action="/api/cart/items"><input type="hidden" name="id" value="{pid}">'
                f"<button>カートに入れる</button></form>")
        return "product", 200, body, None
    if path == "/search":
        q = html.escape(query.get("q", ""))
        return "search", 200, f"<h2>「{q}」の検索結果</h2><p><a href=\"/products/P0001\">{product_name('P0001')}</a></p>", None
    if len(parts) == 2 and parts[0] == "blog" and parts[1] in BLOG_POSTS:
        return "blog", 200, f"<h2>{BLOG_POSTS[parts[1]]}</h2><p>架空のブログ記事です。</p>", None
    if path == "/cart":
        return "cart", 200, '<h2>カート</h2><p>商品が入っています。</p><a href="/checkout">購入手続きへ</a>', None
    if path == "/checkout":
        return "checkout", 200, '<h2>購入手続き</h2><a href="/checkout/complete">注文を確定する（架空）</a>', None
    if path == "/checkout/complete":
        return "complete", 200, "<h2>ご注文ありがとうございました（架空）</h2>", None
    if path == "/error":
        return "error", 500, "<h2>500 Internal Server Error（わざと起こしたエラー）</h2>", None
    return "notfound", 404, "<h2>404 ページが見つかりません</h2>", None


def layout(body):
    return f"""<!doctype html><html lang="ja"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>ほしぞら雑貨店（架空）</title>
<style>body{{font-family:sans-serif;max-width:720px;margin:24px auto;padding:0 16px;color:#1F2937}}
header{{border-bottom:3px solid #4F46E5;margin-bottom:16px}} a{{color:#4F46E5}}
.note{{font-size:12px;color:#6B7280}}</style></head><body>
<header><h1><a href="/" style="text-decoration:none">★ ほしぞら雑貨店</a></h1>
<p class="note">学習用の架空のサイトです。商品の購入はできません。
<a href="/search?q=ランプ">検索</a> ｜ <a href="/cart">カート</a> ｜ <a href="/nothing-here">存在しないページ</a> ｜ <a href="/error">エラー</a></p></header>
{body}</body></html>"""


def mask_ip(ip):
    """個人を特定しにくくするため、IPv4 の末尾を 0 にする（IPv6 は前半だけ残す）。"""
    if "." in ip:
        return ".".join(ip.split(".")[:3] + ["0"])
    return ":".join(ip.split(":")[:3]) + "::"


def device_of(ua):
    u = ua.lower()
    if "bot" in u or "crawler" in u or "spider" in u:
        return "bot"
    if "ipad" in u or "tablet" in u:
        return "tablet"
    if "mobile" in u or "iphone" in u or "android" in u:
        return "mobile"
    return "pc"


def handler(event, context):
    started = time.time()
    http = event["requestContext"]["http"]
    method, path = http["method"], event.get("rawPath", "/")
    headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    cookies = SimpleCookie("; ".join(event.get("cookies") or []))

    # Cookie で「同じブラウザ」と「同じ訪問」を見分ける
    visitor_id = cookies["vid"].value if "vid" in cookies else "v-" + uuid.uuid4().hex[:20]
    session_id = cookies["sid"].value if "sid" in cookies else "s-" + uuid.uuid4().hex[:16]

    page_type, status, body, location = route(method, path, event.get("queryStringParameters") or {})
    page = layout(body) if body else ""
    ua = headers.get("user-agent", "")
    record = {
        "ts": datetime.now(JST).strftime("%Y-%m-%d %H:%M:%S"),
        "visitor_id": visitor_id,
        "session_id": session_id,
        "user_id": None,
        "method": method,
        "path": path + (f"?{event['rawQueryString']}" if event.get("rawQueryString") else ""),
        "page_type": page_type,
        "status": status,
        "bytes": len(page.encode("utf-8")),
        "response_ms": int((time.time() - started) * 1000) + 1,
        "referrer": headers.get("referer", ""),
        "user_agent": ua,
        "device": device_of(ua),
        "ip": mask_ip(http.get("sourceIp", "0.0.0.0")),
        "source": "live",
    }
    data = json.dumps(record, ensure_ascii=False).encode("utf-8")
    for stream in STREAMS:
        try:
            firehose.put_record(DeliveryStreamName=stream, Record={"Data": data})
        except Exception as err:  # ログの送信に失敗しても、ページは表示する
            print(f"! {stream} への送信に失敗しました: {err}")
    print(json.dumps(record, ensure_ascii=False))  # CloudWatch Logs にも残す

    resp_headers = {"content-type": "text/html; charset=utf-8"}
    if location:
        resp_headers["location"] = location
    return {
        "statusCode": status,
        "headers": resp_headers,
        # vid は 1 年、sid はブラウザを閉じるまで（30 分で切れるようにする）
        "cookies": [f"vid={visitor_id}; Path=/; Max-Age=31536000; HttpOnly; Secure; SameSite=Lax",
                    f"sid={session_id}; Path=/; Max-Age=1800; HttpOnly; Secure; SameSite=Lax"],
        "body": page,
    }
