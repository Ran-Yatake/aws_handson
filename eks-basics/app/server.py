"""まめぞう和菓子店の Web サイト（架空のお店・Kubernetes 版）。Python の標準ライブラリの Web サーバーで動く。

パス:
  /         お店のページ（版・Pod の名前・ノードの名前も表示する）
  /whoami   どの Pod が答えたかを JSON で返す（tools/watch.py が使う）
  /healthz  生きているか（liveness プローブ用）
  /readyz   お客さんを受けられるか（readiness プローブ用）
  /staff    店員用の仕込みメモ。X-Staff-Key ヘッダーの合言葉が合うときだけ見せる（Secret の実験用）
  /burn     CPU をわざと使う（06 章の HPA の実験用。本番のアプリには付けない）

実験用のスイッチ（kubectl exec で、Pod の中にファイルを作る）:
  /tmp/not-ready  があると /readyz が 503 になる
  /tmp/broken     があると /healthz が 500 になる
"""
import hmac
import html
import json
import os
import signal
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

# ① 設定は、すべて環境変数で受け取る（値は ConfigMap・Secret・Deployment から来る）
PORT = int(os.environ.get("PORT", "8000"))
VERSION = os.environ.get("APP_VERSION", "dev")
SEASON = os.environ.get("SEASON", "spring")
GREETING = os.environ.get("GREETING", "")
STAFF_KEY = os.environ.get("STAFF_KEY", "")
REGION = os.environ.get("AWS_REGION", "ap-northeast-1")
PARAM_NAME = os.environ.get("TODAY_PARAM", "")  # 「本日のおすすめ」を入れた Parameter Store の名前
WARMUP_MB = int(os.environ.get("WARMUP_MB", "0"))  # 起動時に使うメモリ（07 章のメモリ不足の実験用）

# ② 自分の居場所。Kubernetes が Downward API で教えてくれる
WHERE = {"pod": os.environ.get("POD_NAME", "local"), "node": os.environ.get("NODE_NAME", "-")}

SWITCH_DIR = Path(os.environ.get("SWITCH_DIR", "/tmp"))
NOT_READY, BROKEN = SWITCH_DIR / "not-ready", SWITCH_DIR / "broken"


def log(**fields) -> None:
    """1 行の JSON で標準出力に書く（kubectl logs で見える）"""
    print(json.dumps(fields, ensure_ascii=False), flush=True)


def load_menu() -> dict:
    menus = json.loads(Path(__file__).with_name("menu.json").read_text(encoding="utf-8"))
    if SEASON not in menus:
        log(event="config_error", error=f"SEASON={SEASON} は使えません（{' / '.join(menus)}）")
        sys.exit(1)
    return menus[SEASON]


_today = {"text": "", "until": 0.0}
_lock = threading.Lock()


def todays_pick() -> str:
    """③ 本日のおすすめを Parameter Store から読む（30 秒おぼえておく）。権限は Pod Identity から来る"""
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


def render_page(menu: dict) -> str:
    items = "".join(
        f"<li><b>{html.escape(i['name'])}</b><span>{i['price']} 円</span><p>{html.escape(i['note'])}</p></li>"
        for i in menu["items"]
    )
    # v2 で追加した機能（ローリング更新で、画面が変わったことを見るため）
    stamp = '<p class="stamp">★ 新機能：スタンプカードを始めました（10 個で大福 1 つ）</p>' if VERSION == "v2" else ""
    return f"""<!DOCTYPE html>
<html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>まめぞう和菓子店</title><style>
body{{margin:0;font-family:"Yu Gothic",Meiryo,sans-serif;background:#FBF7F0;color:#3A2E28}}
header{{background:{menu['color']};color:#fff;padding:28px 20px;text-align:center}}
main{{max-width:640px;margin:auto;padding:20px}}
.today{{background:#fff;border-left:6px solid {menu['color']};padding:12px 16px}}
.stamp{{background:#FEF3C7;padding:12px 16px;border-radius:8px}}
ul{{list-style:none;padding:0}} li{{background:#fff;border-radius:8px;padding:12px 16px;margin:10px 0}}
li span{{float:right}} li p{{margin:4px 0 0;font-size:.9em;color:#6B5B52}}
footer{{font-family:Consolas,monospace;font-size:.85em;background:#3A2E28;color:#fff;padding:12px 20px}}
</style></head><body>
<header><h1>まめぞう和菓子店</h1><div>{html.escape(menu['label'])}</div><div>{html.escape(GREETING)}</div></header>
<main>{stamp}<p class="today"><b>本日のおすすめ</b><br>{html.escape(todays_pick())}</p><ul>{items}</ul>
<p>※ 学習用の架空のお店です。</p></main>
<footer>version: {html.escape(VERSION)} ／ pod: {html.escape(WHERE['pod'])} ／ node: {html.escape(WHERE['node'])}</footer>
</body></html>"""


def burn(ms: int) -> int:
    """指定したミリ秒ぶん、このスレッドで CPU を使う（最大 500 ミリ秒）"""
    ms = max(1, min(ms, 500))
    end = time.thread_time() + ms / 1000
    while time.thread_time() < end:
        pass
    return ms


class Handler(BaseHTTPRequestHandler):
    menu: dict = {}

    def do_GET(self):
        url = urlparse(self.path)
        # ④ プローブ用の 2 つのパス。意味を分けておく
        if url.path == "/healthz":
            return self.reply(500, "broken") if BROKEN.exists() else self.reply(200, "ok")
        if url.path == "/readyz":
            return self.reply(503, "not ready") if NOT_READY.exists() else self.reply(200, "ready")
        if url.path == "/":
            return self.reply(200, render_page(self.menu), "text/html")
        if url.path == "/whoami":
            return self.reply_json(200, {"version": VERSION, "season": SEASON, **WHERE})
        if url.path == "/staff":
            return self.staff()
        if url.path == "/burn":
            try:
                ms = int(parse_qs(url.query).get("ms", ["100"])[0])
            except ValueError:
                return self.reply(400, "ms は数字で指定してください")
            return self.reply_json(200, {"burned_ms": burn(ms), **WHERE})
        return self.reply(404, "not found")

    def staff(self) -> None:
        given = self.headers.get("X-Staff-Key", "")
        # compare_digest は、合言葉を 1 文字ずつ当てる攻撃に強い比べ方
        if not STAFF_KEY or not hmac.compare_digest(given.encode(), STAFF_KEY.encode()):
            return self.reply_json(403, {"error": "合言葉がちがいます"})
        return self.reply_json(200, {"memo": "あすの仕込み：大福 120 個・さくらもち 80 個", **WHERE})

    def reply_json(self, status: int, data: dict) -> None:
        self.reply(status, json.dumps(data, ensure_ascii=False), "application/json")

    def reply(self, status: int, body: str, ctype: str = "text/plain") -> None:
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", f"{ctype}; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)
        # うまくいったプローブと負荷の実験は数が多いので、ログに書かない
        path = urlparse(self.path).path
        if path == "/burn" or (path in ("/healthz", "/readyz") and status == 200):
            return
        log(event="access", path=path, status=status, version=VERSION, pod=WHERE["pod"])

    def log_message(self, *args):  # 既定のアクセスログは使わない
        pass


def main() -> None:
    log(event="starting", version=VERSION, season=SEASON, port=PORT, **WHERE)
    for switch in (NOT_READY, BROKEN):  # 前の実験のスイッチが残っていたら片付ける
        switch.unlink(missing_ok=True)
    Handler.menu = load_menu()
    if WARMUP_MB:
        log(event="warmup", mb=WARMUP_MB)
        Handler.warmup = [bytearray(b"x" * 1024 * 1024) for _ in range(WARMUP_MB)]

    server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)

    def stop(signum, frame):
        # ⑤ Kubernetes は Pod を止めるとき、まず SIGTERM を送る。受け取ったら、きれいに終わる
        log(event="stopping", signal=signum, pod=WHERE["pod"])
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    log(event="started", pod=WHERE["pod"])
    server.serve_forever()
    server.server_close()
    log(event="stopped", pod=WHERE["pod"])


if __name__ == "__main__":
    main()
