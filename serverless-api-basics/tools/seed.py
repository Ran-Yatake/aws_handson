"""05 章：サンプルのお知らせを API 経由でまとめて投稿する。

★ 標準ライブラリだけで動きます（AWS の認証情報は不要）。

使い方:
  python seed.py https://xxxx.execute-api.ap-northeast-1.amazonaws.com
"""
import argparse
import json
import urllib.error
import urllib.request

# すべて架空のお知らせ
SAMPLES = [
    {"title": "12 月の工作の日", "category": "持ち物", "author": "そらいろクラブ 先生",
     "body": "12 月 24 日（木）は牛乳パックで工作をします。空の牛乳パックを 1 本持ってきてください。"},
    {"title": "冬休みの開所時間", "category": "お知らせ", "author": "そらいろクラブ 先生",
     "body": "冬休み中は 8 時から 18 時まで開所します。12 月 29 日から 1 月 3 日はお休みです。"},
    {"title": "今週のおやつ", "category": "おやつ", "author": "おやつ係",
     "body": "月：おにぎり　火：ふかしいも　水：ヨーグルト　木：クッキー　金：みかん"},
    {"title": "お楽しみ会", "category": "行事", "author": "そらいろクラブ 先生",
     "body": "1 月 8 日（金）の午後にお楽しみ会をします。けん玉・こま回し大会もあります。"},
    {"title": "上ばきの持ち帰り", "category": "持ち物", "author": "そらいろクラブ 先生",
     "body": "冬休みの前に、上ばきを持ち帰って洗ってください。"},
]


def post(url: str, notice: dict) -> None:
    req = urllib.request.Request(
        url, data=json.dumps(notice, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=30) as res:
            data = json.loads(res.read().decode("utf-8"))
            print(f"  {res.status}  {data['noticeId']}  {notice['title']}")
    except urllib.error.HTTPError as e:
        print(f"  {e.code}  失敗: {notice['title']}  {e.read().decode('utf-8', 'replace')}")


def main() -> None:
    parser = argparse.ArgumentParser(description="サンプルのお知らせを投稿する")
    parser.add_argument("api_url", help="API Gateway の URL")
    args = parser.parse_args()
    base = args.api_url.rstrip("/")
    url = base if base.endswith("/notices") else base + "/notices"
    print(f"POST {url}")
    for notice in SAMPLES:
        post(url, notice)


if __name__ == "__main__":
    main()
