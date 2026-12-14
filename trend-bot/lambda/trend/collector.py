"""データソースから記事・投稿を集めて、Kinesis Data Streams に送る。

EventBridge Scheduler から 15 分ごとに呼び出される。
データソースは環境変数 SOURCES（infra/sources.json の内容）で設定する。

どのデータソースも、次の「共通形式」に変換してから Kinesis に送る:
    {"id": "hn-4242", "source": "hackernews", "lang": "en", "text": "...",
     "url": "https://...", "publishedAt": "2026-12-08T10:15:00+00:00",
     "collectedAt": "2026-12-08T10:30:00+00:00"}

publishedAt = 元の記事が公開された時刻、collectedAt = このボットが集めた時刻。
トレンドの集計には collectedAt を使う（古い人気記事も「今話題のもの」として数えるため）。
"""

import hashlib
import html
import json
import os
import re
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import boto3

STREAM_NAME = os.environ["STREAM_NAME"]
SOURCES = json.loads(os.environ.get("SOURCES", "[]"))
USER_AGENT = "trend-bot-learning/1.0 (AWS hands-on for students)"
HN_API = "https://hacker-news.firebaseio.com/v0"

kinesis = boto3.client("kinesis")


def handler(event, context):
    total = 0
    for source in SOURCES:
        try:
            posts = COLLECTORS[source["type"]](source)
        except Exception as err:  # 1 つのソースが失敗しても、他のソースは続ける
            print(f"! {source['name']} の収集に失敗しました: {err}")
            continue
        now = datetime.now(timezone.utc).isoformat()
        for post in posts:
            post["collectedAt"] = now
        put_to_kinesis(posts, partition_key=source["name"])
        print(f"{source['name']}: {len(posts)} 件を Kinesis に送りました")
        total += len(posts)
    return {"sent": total}


# ---------- データソースごとの収集 ----------
def fetch_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=10) as res:
        return json.loads(res.read())


def collect_hackernews(source):
    """Hacker News 公式 API: 人気記事の ID 一覧を取り、各記事の中身を並列で取得する。"""
    ids = fetch_json(f"{HN_API}/topstories.json")[: source.get("limit", 30)]
    with ThreadPoolExecutor(max_workers=8) as pool:
        items = list(pool.map(lambda i: fetch_json(f"{HN_API}/item/{i}.json"), ids))

    posts = []
    for item in items:
        if not item or item.get("type") != "story" or not item.get("title"):
            continue
        posts.append(
            {
                "id": f"hn-{item['id']}",
                "source": source["name"],
                "lang": source.get("lang", "en"),
                "text": item["title"],
                "url": item.get("url") or f"https://news.ycombinator.com/item?id={item['id']}",
                "publishedAt": datetime.fromtimestamp(item["time"], timezone.utc).isoformat(),
            }
        )
    return posts


def collect_rss(source):
    """RSS 2.0 / Atom フィードを読む。利用規約を確認したフィードだけを設定すること。"""
    req = urllib.request.Request(source["url"], headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=10) as res:
        root = ET.fromstring(res.read())

    atom = "{http://www.w3.org/2005/Atom}"
    entries = root.findall("./channel/item") or root.findall(f"{atom}entry")
    posts = []
    for entry in entries[: source.get("limit", 30)]:
        title = (entry.findtext("title") or entry.findtext(f"{atom}title") or "").strip()
        link = entry.findtext("link") or ""
        if not link:
            link_el = entry.find(f"{atom}link")
            link = link_el.get("href", "") if link_el is not None else ""
        summary = entry.findtext("description") or entry.findtext(f"{atom}summary") or ""
        published = entry.findtext("pubDate") or entry.findtext(f"{atom}updated") or ""
        if not title or not link:
            continue
        text = f"{title} {strip_html(summary)}".strip()[:300]
        posts.append(
            {
                "id": "rss-" + hashlib.sha1(link.encode()).hexdigest()[:16],
                "source": source["name"],
                "lang": source.get("lang", "ja"),
                "text": text,
                "url": link.strip(),
                "publishedAt": parse_date(published),
            }
        )
    return posts


COLLECTORS = {"hackernews": collect_hackernews, "rss": collect_rss}


# ---------- ユーティリティ ----------
def strip_html(value):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", value))).strip()


def parse_date(value):
    """RSS（RFC 822 形式）と Atom（ISO 8601 形式）の日時を ISO 8601 にそろえる。"""
    for parse in (parsedate_to_datetime, lambda v: datetime.fromisoformat(v.replace("Z", "+00:00"))):
        try:
            dt = parse(value)
            return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).isoformat()
        except (TypeError, ValueError):
            continue
    return datetime.now(timezone.utc).isoformat()


def put_to_kinesis(posts, partition_key):
    """PutRecords は 1 回で 500 件まで。失敗したレコードがあればログに出す。"""
    for i in range(0, len(posts), 500):
        chunk = posts[i : i + 500]
        result = kinesis.put_records(
            StreamName=STREAM_NAME,
            Records=[
                {"Data": json.dumps(p, ensure_ascii=False).encode("utf-8"), "PartitionKey": partition_key}
                for p in chunk
            ],
        )
        if result["FailedRecordCount"]:
            print(f"! {result['FailedRecordCount']} 件の送信に失敗しました")
