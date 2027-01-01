"""7 番の問い合わせ用：体操クラブの申し込みページを、自分の PC だけで開く（http://localhost:8000）

使い方:
  python serve_page.py --api https://xxxxxxxxxx.execute-api.ap-northeast-1.amazonaws.com
止めるときは Ctrl+C
"""
import argparse
import http.server
import pathlib
import re

PAGE = pathlib.Path(__file__).with_name("page") / "index.html"


def make_handler(api: str):
    html = PAGE.read_text(encoding="utf-8").replace("__API_URL__", api).encode("utf-8")

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            ok = self.path.split("?")[0] in ("/", "/index.html")
            self.send_response(200 if ok else 404)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(html if ok else b"not found")

    return Handler


def main() -> None:
    p = argparse.ArgumentParser(description="申し込みページを http://localhost:8000 で開く")
    p.add_argument("--api", required=True, help="デプロイの出力 ApiUrl の値")
    api = p.parse_args().api.rstrip("/")
    if not re.fullmatch(r"https?://[A-Za-z0-9.:-]+", api):
        p.error("--api には、出力の ApiUrl をそのまま指定してください")
    print("http://localhost:8000 をブラウザーで開いてください（止めるときは Ctrl+C）")
    try:
        # 自分の PC からだけ開けるように、127.0.0.1 で待つ
        http.server.ThreadingHTTPServer(("127.0.0.1", 8000), make_handler(api)).serve_forever()
    except KeyboardInterrupt:
        print("\n終了しました")


if __name__ == "__main__":
    main()
