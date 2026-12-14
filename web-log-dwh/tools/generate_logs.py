"""架空の EC サイト「ほしぞら雑貨店」のアクセスログを生成して、Amazon Data Firehose に送る。

本物のサイトのアクセスの代わりに、次のような「それらしい」ログを作る:
    - 昼休み（12 時台）と夜（20〜23 時台）にアクセスが多く、週末はさらに多い
    - トップ → カテゴリ → 商品 → カート → 購入手続き → 購入完了 と進むほど人が減る（ファネル）
    - 人気の商品は一部に集中する
    - 検索エンジン・SNS・広告などから流入し、ボット（クローラー）も混ざる
    - ある日の夜に「購入手続きでエラーが多発する障害」が起きている（分析で見つけてみよう）

使い方:
    python generate_logs.py                         # 直近 7 日分（約 45 万行）を 2 本の Firehose に送る
    python generate_logs.py --sessions-per-day 5000 # 少なめ（約 11 万行）
    python generate_logs.py --out sample.jsonl      # 送らずにファイルに書き出す（中身の確認用）
    python generate_logs.py --targets parquet       # Parquet 用の Firehose にだけ送る

同じ --seed なら、毎回同じログが生成される。
"""

import argparse
import itertools
import json
import math
import random
import sys
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

JST = timezone(timedelta(hours=9))
SITE = "https://shop.example"

# ---------- サイトの中身（架空） ----------
CATEGORIES = ["kitchen", "stationery", "interior", "lighting", "textile", "garden", "outdoor", "gift"]
PRODUCTS = [f"P{i:04d}" for i in range(1, 121)]  # 120 商品
PRODUCT_CATEGORY = {p: CATEGORIES[i % len(CATEGORIES)] for i, p in enumerate(PRODUCTS)}
# 人気の順位（商品番号をばらけさせる）と、順位ごとの選ばれやすさ（Zipf 分布に近い形）
PRODUCTS_BY_RANK = [PRODUCTS[(i * 37) % len(PRODUCTS)] for i in range(len(PRODUCTS))]
PRODUCT_CUM_WEIGHTS = list(itertools.accumulate(1 / (r + 4) ** 1.1 for r in range(len(PRODUCTS))))
BLOG_POSTS = [
    "winter-lights", "tea-time-goods", "desk-makeover", "gift-guide-2026", "small-garden",
    "camp-kitchen", "notebook-review", "cozy-blanket", "lamp-diy", "kitchen-storage",
    "stationery-haul", "plant-care", "room-scent", "picnic-set", "letter-writing",
]
SEARCH_WORDS = ["マグカップ", "ランプ", "ノート", "ブランケット", "鉢植え", "ギフト", "キャンドル", "収納", "ペン", "ランタン"]

# ---------- 訪問者の環境 ----------
USER_AGENTS = {
    "pc": [
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Safari/605.1.15",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:133.0) Gecko/20100101 Firefox/133.0",
    ],
    "mobile": [
        "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1",
        "Mozilla/5.0 (Linux; Android 14; Mobile) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36",
    ],
    "tablet": [
        "Mozilla/5.0 (iPad; CPU OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1",
    ],
}
BOT_AGENTS = [
    "ExampleSearchBot/2.1 (+https://search-a.example/bot)",
    "FictionalCrawler/1.0 (+https://crawler.example/about)",
]
# 流入元（セッションの最初のページのリファラ）と、その割合
REFERRERS = [
    ("", 0.33),  # 直接（ブックマーク・URL 直打ち）
    ("https://www.search-a.example/search?q=", 0.22),
    ("https://search-b.example/web?q=", 0.08),
    ("https://social-x.example/post/", 0.12),
    ("https://photo-sns.example/p/", 0.08),
    ("https://ads.example/click?campaign=winter_sale", 0.10),
    ("https://mail.shop.example/newsletter", 0.07),
]
# IP アドレスはドキュメント用に予約された範囲（RFC 5737）だけを使う
IP_PREFIXES = ["192.0.2.", "198.51.100.", "203.0.113."]

# 時間帯ごとのアクセスの多さ（0 時〜23 時）
HOUR_WEIGHTS = [3, 2, 1, 1, 1, 1, 2, 4, 6, 6, 6, 7, 10, 8, 6, 6, 6, 7, 8, 9, 11, 12, 11, 7]


class Generator:
    def __init__(self, seed, days, sessions_per_day, end_date):
        self.rng = random.Random(seed)
        self.days = days
        self.sessions_per_day = sessions_per_day
        self.end_date = end_date  # この日の前日までを生成する
        # リピーター用の訪問者の一覧（visitor_id, device, user_agent, ip, user_id）
        self.visitors = []
        self.user_seq = 0
        # 障害を起こす日（最終日の 3 日前）と時間帯（20:00〜20:59）
        self.incident_day = end_date - timedelta(days=3)

    # ---------- 訪問者 ----------
    def new_visitor(self):
        rng = self.rng
        device = rng.choices(["mobile", "pc", "tablet"], weights=[62, 33, 5])[0]
        user_id = None
        if rng.random() < 0.3:  # 3 割は会員
            self.user_seq += 1
            user_id = f"U{self.user_seq:06d}"
        v = {
            "visitor_id": "v-" + uuid.UUID(int=rng.getrandbits(128)).hex[:20],
            "device": device,
            "user_agent": rng.choice(USER_AGENTS[device]),
            "ip": rng.choice(IP_PREFIXES) + str(rng.randint(1, 254)),
            "user_id": user_id,
        }
        self.visitors.append(v)
        return v

    def pick_visitor(self):
        if self.visitors and self.rng.random() < 0.35:  # 35% はリピーター
            return self.rng.choice(self.visitors)
        return self.new_visitor()

    # ---------- ページ ----------
    def product(self):
        # 人気は一部の商品に集中する（順位が高いほど選ばれやすい）
        return self.rng.choices(PRODUCTS_BY_RANK, cum_weights=PRODUCT_CUM_WEIGHTS)[0]

    def page(self, page_type, current=None):
        rng = self.rng
        if page_type == "top":
            return "/"
        if page_type == "category":
            return f"/category/{rng.choice(CATEGORIES)}"
        if page_type == "product":
            return f"/products/{self.product()}"
        if page_type == "search":
            return f"/search?q={rng.choice(SEARCH_WORDS)}"
        if page_type == "blog":
            return f"/blog/{rng.choice(BLOG_POSTS)}"
        if page_type == "cart":
            return "/cart"
        if page_type == "checkout":
            return "/checkout"
        if page_type == "complete":
            return "/checkout/complete"
        raise ValueError(page_type)

    # 今いるページから、次にどこへ行くか（None = 帰る）
    NEXT = {
        "top": [("category", 45), ("search", 15), ("blog", 8), ("product", 12), (None, 20)],
        "category": [("product", 58), ("category", 10), ("search", 5), (None, 27)],
        "search": [("product", 55), ("search", 15), (None, 30)],
        "blog": [("product", 18), ("blog", 22), ("top", 10), (None, 50)],
        "product": [("product", 22), ("cart", 13), ("category", 12), ("search", 5), (None, 48)],
        "cart": [("checkout", 55), ("product", 15), (None, 30)],
        "checkout": [("complete", 72), ("cart", 8), (None, 20)],
        "complete": [("top", 15), (None, 85)],
    }
    LANDING = [("top", 40), ("product", 25), ("blog", 20), ("category", 15)]

    def next_page_type(self, current):
        choices, weights = zip(*self.NEXT[current])
        return self.rng.choices(choices, weights=weights)[0]

    def response(self, page_type, when):
        """ステータスコード・応答時間・バイト数を決める。"""
        rng = self.rng
        base = {"top": 90, "category": 120, "product": 140, "search": 320, "blog": 110,
                "cart": 150, "checkout": 380, "complete": 260, "api": 60}[page_type]
        ms = int(base * math.exp(rng.gauss(0, 0.45)))
        size = {"top": 48000, "category": 36000, "product": 42000, "search": 30000, "blog": 52000,
                "cart": 18000, "checkout": 16000, "complete": 9000, "api": 300}[page_type]
        status = 200
        # 障害: 購入手続きが 20 時台に 40% の確率で 503、遅くもなる
        incident = when.date() == self.incident_day and when.hour == 20
        if incident and page_type in ("checkout", "complete", "api"):
            ms = int(ms * rng.uniform(4, 12))
            if rng.random() < 0.4:
                status = 503
        elif rng.random() < 0.002:  # ふだんもごくまれに 500
            status = 500
        if status >= 500:
            size = 1200
        return status, ms, int(size * rng.uniform(0.85, 1.15))

    def record(self, when, v, session_id, method, path, page_type, status, size, ms, referrer):
        return {
            "ts": when.strftime("%Y-%m-%d %H:%M:%S"),
            "visitor_id": v["visitor_id"],
            "session_id": session_id,
            "user_id": v["user_id"],
            "method": method,
            "path": path,
            "page_type": page_type,
            "status": status,
            "bytes": size,
            "response_ms": ms,
            "referrer": referrer,
            "user_agent": v["user_agent"],
            "device": v["device"],
            "ip": v["ip"],
            "source": "generator",
        }

    # ---------- 1 回の訪問（セッション） ----------
    def session(self, start):
        rng = self.rng
        v = self.pick_visitor()
        session_id = "s-" + uuid.UUID(int=rng.getrandbits(128)).hex[:16]
        ref_base = rng.choices([r for r, _ in REFERRERS], weights=[w for _, w in REFERRERS])[0]
        if ref_base.endswith("q="):
            ref_base += rng.choice(SEARCH_WORDS)
        elif ref_base.endswith("/"):
            ref_base += str(rng.randint(100000, 999999))

        page_type = rng.choices([p for p, _ in self.LANDING], weights=[w for _, w in self.LANDING])[0]
        referrer, when, rows = ref_base, start, []
        for _ in range(30):  # 念のため 1 セッション最大 30 ページ
            path = self.page(page_type)
            if page_type == "cart":  # カートを開く前に「カートに追加」の API を呼ぶ
                status, ms, size = self.response("api", when)
                rows.append(self.record(when, v, session_id, "POST", "/api/cart/items", "api", status, size, ms, referrer))
                when += timedelta(seconds=rng.uniform(0.5, 2))
            status, ms, size = self.response(page_type, when)
            if page_type == "complete":
                rows.append(self.record(when, v, session_id, "POST", "/api/orders", "api", status, 300, ms, referrer))
            rows.append(self.record(when, v, session_id, "GET", path, page_type, status, size, ms, referrer))
            if status >= 500 and rng.random() < 0.7:  # エラーが出たら 7 割の人はあきらめて帰る
                break
            nxt = self.next_page_type(page_type)
            if nxt is None:
                break
            referrer = SITE + path
            when += timedelta(seconds=rng.expovariate(1 / 35) + 2)
            page_type = nxt
        return rows

    def bot_session(self, start):
        """ボット: 商品ページを短い間隔で次々に読む。存在しない URL にもアクセスする。"""
        rng = self.rng
        ua = rng.choice(BOT_AGENTS)
        v = {"visitor_id": "bot-" + ua.split("/")[0].lower(), "device": "bot", "user_agent": ua,
             "ip": "198.51.100." + str(rng.randint(200, 210)), "user_id": None}
        session_id = "s-" + uuid.UUID(int=rng.getrandbits(128)).hex[:16]
        rows, when = [], start
        for _ in range(rng.randint(5, 30)):
            if rng.random() < 0.08:
                path = rng.choice(["/products/P9999", "/old-shop/index.html", "/wp-login.php", "/sale-2024"])
                status, ms, size = 404, rng.randint(20, 60), 2100
                page_type = "notfound"
            else:
                page_type = rng.choice(["product", "product", "category", "blog"])
                path = self.page(page_type)
                status, ms, size = self.response(page_type, when)
            rows.append(self.record(when, v, session_id, "GET", path, page_type, status, size, ms, ""))
            when += timedelta(seconds=rng.uniform(0.5, 3))
        return rows

    # ---------- 1 日分 ----------
    def day(self, date):
        rng = self.rng
        weekend = date.weekday() >= 5
        n = int(self.sessions_per_day * (1.3 if weekend else 1.0) * rng.uniform(0.9, 1.1))
        rows = []
        for _ in range(n):
            hour = rng.choices(range(24), weights=HOUR_WEIGHTS)[0]
            start = datetime(date.year, date.month, date.day, hour, tzinfo=JST) + timedelta(seconds=rng.uniform(0, 3600))
            if rng.random() < 0.02:  # 2% はボット
                rows.extend(self.bot_session(start))
            else:
                rows.extend(self.session(start))
            # ユーザーが間違った URL を開く（404）
            if rng.random() < 0.01:
                v = self.pick_visitor()
                rows.append(self.record(start, v, "s-" + uuid.UUID(int=rng.getrandbits(128)).hex[:16], "GET",
                                        "/products/P" + str(rng.randint(2000, 2999)), "notfound", 404, 2100,
                                        rng.randint(20, 60), ""))
        rows.sort(key=lambda r: r["ts"])
        return rows

    def all_days(self):
        for i in range(self.days, 0, -1):
            date = self.end_date - timedelta(days=i)
            yield date, self.day(date)


# ---------- Firehose への送信 ----------
class Sender:
    def __init__(self, streams, region, workers):
        import boto3  # --out だけのときは boto3 がなくても動くように、ここで読み込む

        self.client = boto3.client("firehose", region_name=region)
        self.streams = streams
        self.pool = ThreadPoolExecutor(max_workers=workers)
        self.lock = threading.Lock()
        self.sent = {s: 0 for s in streams}
        self.failed = {s: 0 for s in streams}

    def put_batch(self, stream, records):
        """PutRecordBatch（最大 500 件）。失敗した分だけ、待ち時間を延ばしながら送り直す。"""
        data = [{"Data": json.dumps(r, ensure_ascii=False).encode("utf-8")} for r in records]
        for attempt in range(8):
            try:
                res = self.client.put_record_batch(DeliveryStreamName=stream, Records=data)
            except self.client.exceptions.ServiceUnavailableException:
                time.sleep(min(2 ** attempt * 0.5, 20))  # 送りすぎ（スロットリング）
                continue
            if res["FailedPutCount"] == 0:
                with self.lock:
                    self.sent[stream] += len(data)
                return
            # 失敗したレコードだけを取り出して送り直す
            ok = len(data) - res["FailedPutCount"]
            with self.lock:
                self.sent[stream] += ok
            data = [d for d, r in zip(data, res["RequestResponses"]) if "ErrorCode" in r]
            time.sleep(min(2 ** attempt * 0.5, 20))
        with self.lock:
            self.failed[stream] += len(data)

    def submit(self, records):
        return [self.pool.submit(self.put_batch, s, records) for s in self.streams]


def main():
    parser = argparse.ArgumentParser(description="架空の EC サイトのアクセスログを生成して Firehose に送ります")
    parser.add_argument("--days", type=int, default=7, help="何日分を生成するか（既定: 7）")
    parser.add_argument("--sessions-per-day", type=int, default=20000, help="1 日あたりの訪問数（既定: 20000 ≒ 1 日 6〜9 万行）")
    parser.add_argument("--seed", type=int, default=2026, help="乱数の種（同じなら同じログになる）")
    parser.add_argument("--end-date", default=None, help="この日の前日までを生成（YYYY-MM-DD。既定: 今日）")
    parser.add_argument("--targets", default="parquet,json", help="送り先（parquet,json のどちらか、または両方）")
    parser.add_argument("--prefix", default="weblog-dwh", help="Firehose のストリーム名の先頭（既定: weblog-dwh）")
    parser.add_argument("--region", default=None, help="リージョン（省略時は AWS CLI の設定を使う）")
    parser.add_argument("--workers", type=int, default=4, help="同時に送るスレッド数")
    parser.add_argument("--out", default=None, help="Firehose に送らず、JSON Lines のファイルに書き出す")
    args = parser.parse_args()

    end_date = (datetime.strptime(args.end_date, "%Y-%m-%d").date() if args.end_date
                else datetime.now(JST).date())
    gen = Generator(args.seed, args.days, args.sessions_per_day, end_date)
    print(f"{end_date - timedelta(days=args.days)} 〜 {end_date - timedelta(days=1)} の {args.days} 日分を生成します")
    print(f"（障害が起きる日: {gen.incident_day} の 20 時台）")

    if args.out:
        total = 0
        with open(args.out, "w", encoding="utf-8") as f:
            for date, rows in gen.all_days():
                for r in rows:
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")
                total += len(rows)
                print(f"  {date}: {len(rows):,} 行")
        print(f"合計 {total:,} 行を {args.out} に書き出しました")
        return

    streams = [f"{args.prefix}-{t.strip()}" for t in args.targets.split(",") if t.strip()]
    sender = Sender(streams, args.region, args.workers)
    started = time.time()
    total, futures = 0, []
    for date, rows in gen.all_days():
        for i in range(0, len(rows), 500):
            futures += sender.submit(rows[i:i + 500])
        total += len(rows)
        # 送信待ちがたまりすぎないように、1 日分ずつ送り終えてから次の日を作る
        for fu in futures:
            fu.result()
        futures = []
        elapsed = time.time() - started
        print(f"  {date}: {len(rows):,} 行を送信（累計 {total:,} 行・{elapsed:.0f} 秒）")

    print()
    for s in streams:
        print(f"{s}: 成功 {sender.sent[s]:,} 件 / 失敗 {sender.failed[s]:,} 件")
    if any(sender.failed.values()):
        print("! 送れなかったレコードがあります。少し待ってから、もう一度実行してください。", file=sys.stderr)
    print("Firehose は最大 60 秒ためてから S3 に書き出します。1〜2 分待ってから S3 を確認しましょう。")


if __name__ == "__main__":
    main()
