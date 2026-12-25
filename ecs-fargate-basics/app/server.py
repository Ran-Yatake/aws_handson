"""まめぞう和菓子店の Web サイト（架空のお店）。Python の標準ライブラリの Web サーバーで動く。

パス:
  /        お店のページ（版・タスク ID・AZ も表示する）
  /whoami  どのタスクが答えたかを JSON で返す（tools/watch.py が使う）
  /health  ALB のヘルスチェック用。ok を返す
  /burn    CPU をわざと使う（06 章の Auto Scaling の実験用。本番のアプリには付けない）
"""
import html
import json
import os
import signal
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

PORT = int(os.environ.get("PORT", "8000"))
VERSION = os.environ.get("APP_VERSION", "dev")
SEASON = os.environ.get("SEASON", "spring")
REGION = os.environ.get("AWS_REGION", "ap-northeast-1")
PARAM_NAME = os.environ.get("TODAY_PARAM", "")  # 「本日のおすすめ」を入れた Parameter Store の名前
MENU = json.loads(Path(__file__).with_name("menu.json").read_text(encoding="utf-8"))[SEASON]


def log(**fields) -> None:
    """1 行の JSON で標準出力に書く（awslogs が CloudWatch Logs に送ってくれる）"""
    print(json.dumps(fields, ensure_ascii=False), flush=True)


def read_task_info() -> dict:
    """自分のタスク ID と AZ を、ECS のタスクメタデータから読む（ECS の外では local）"""
    base = os.environ.get("ECS_CONTAINER_METADATA_URI_V4")
    if not base:
        return {"task": "local", "az": "-"}
    try:
        with urllib.request.urlopen(f"{base}/task", timeout=2) as res:
            data = json.load(res)
        return {"task": data["TaskARN"].rsplit("/", 1)[-1], "az": data.get("AvailabilityZone", "-")}
    except (OSError, ValueError, KeyError) as e:
        log(event="metadata_error", error=str(e))
        return {"task": "unknown", "az": "-"}


TASK = read_task_info()

_today = {"text": "", "until": 0.0}
_lock = threading.Lock()


def todays_pick() -> str:
    """本日のおすすめを Parameter Store から読む（30 秒おぼえておく）。権限は「タスクロール」を使う"""
    if not PARAM_NAME:
        return "（環境変数 TODAY_PARAM が設定されていません）"
    with _lock:
        if time.time() < _today["until"]:
            return _today["text"]
        try:
            import boto3
            from botocore.config import Config

            conf = Config(connect_timeout=2, read_timeout=2, retries={"max_attempts": 1})
            ssm = boto3.client("ssm", region_name=REGION, config=conf)
            text = ssm.get_parameter(Name=PARAM_NAME)["Parameter"]["Value"]
        except Exception as e:  # 読めなくても、お店のページは出す
            log(event="today_error", error=f"{type(e).__name__}: {e}")
            text = f"（読めませんでした：{type(e).__name__}）"
        _today.update(text=text, until=time.time() + 30)
        return text


def render_page() -> str:
    items = "".join(
        f"<li><b>{html.escape(i['name'])}</b><span>{i['price']} 円</span><p>{html.escape(i['note'])}</p></li>"
        for i in MENU["items"]
    )
    return f"""<!DOCTYPE html>
<html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>まめぞう和菓子店</title><style>
body{{margin:0;font-family:"Yu Gothic",Meiryo,sans-serif;background:#FBF7F0;color:#3A2E28}}
header{{background:{MENU['color']};color:#fff;padding:28px 20px;text-align:center}}
main{{max-width:640px;margin:auto;padding:20px}}
.today{{background:#fff;border-left:6px solid {MENU['color']};padding:12px 16px}}
ul{{list-style:none;padding:0}} li{{background:#fff;border-radius:8px;padding:12px 16px;margin:10px 0}}
li span{{float:right}} li p{{margin:4px 0 0;font-size:.9em;color:#6B5B52}}
footer{{font-family:Consolas,monospace;font-size:.85em;background:#3A2E28;color:#fff;padding:12px 20px}}
</style></head><body>
<header><h1>まめぞう和菓子店</h1><div>{html.escape(MENU['label'])}</div></header>
<main><p class="today"><b>本日のおすすめ</b><br>{html.escape(todays_pick())}</p><ul>{items}</ul>
<p>※ 学習用の架空のお店です。</p></main>
<footer>version: {html.escape(VERSION)} ／ task: {html.escape(TASK['task'])} ／ AZ: {html.escape(TASK['az'])}</footer>
</body></html>"""


def burn(ms: int) -> int:
    """指定したミリ秒ぶん、このスレッドで CPU を使う（最大 500 ミリ秒）"""
    ms = max(1, min(ms, 500))
    end = time.thread_time() + ms / 1000
    n = 0
    while time.thread_time() < end:
        n += 1
    return ms


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        url = urlparse(self.path)
        if url.path == "/health":
            return self.reply(200, "ok", "text/plain")
        if url.path == "/":
            return self.reply(200, render_page(), "text/html")
        if url.path == "/whoami":
            return self.reply(200, json.dumps({"version": VERSION, **TASK}), "application/json")
        if url.path == "/burn":
            try:
                ms = int(parse_qs(url.query).get("ms", ["100"])[0])
            except ValueError:
                return self.reply(400, "ms は数字で指定してください", "text/plain")
            return self.reply(200, json.dumps({"burned_ms": burn(ms), **TASK}), "application/json")
        return self.reply(404, "not found", "text/plain")

    def reply(self, status: int, body: str, ctype: str) -> None:
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", f"{ctype}; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)
        # ヘルスチェックと負荷の実験は数が多いので、ログに書かない
        if not self.path.startswith(("/health", "/burn")):
            log(event="access", path=self.path, status=status, version=VERSION, task=TASK["task"][:8])

    def log_message(self, *args):  # 既定のアクセスログは使わない
        pass


def main() -> None:
    server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)

    def stop(signum, frame):
        # ECS はタスクを止めるとき、まず SIGTERM を送る。受け取ったら、きれいに終わる
        log(event="stopping", signal=signum, task=TASK["task"][:8])
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    log(event="started", version=VERSION, season=SEASON, port=PORT, **TASK)
    server.serve_forever()
    server.server_close()
    log(event="stopped")


if __name__ == "__main__":
    main()
