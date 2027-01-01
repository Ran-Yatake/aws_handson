"""注文台帳の Web アプリ。古いサーバーでも、新しいサーバーでも、このファイルは同じもの"""
import os
import re
import secrets

from flask import Flask, abort, jsonify, redirect, render_template, request, send_file, url_for

from . import config, db, store

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024  # 添付は 2 MB まで
ALLOWED_EXTENSIONS = {"txt", "png", "jpg", "jpeg", "pdf"}


def transaction():
    return db.transaction(db.connect(config.load()["db"]))


def ensure_writable():
    """引っ越し中（readonly）は、書き込みをすべて断る"""
    if config.is_readonly(config.load()):
        abort(503)


@app.context_processor
def common_values():
    conf = config.load()
    return {"server_label": conf.get("app", "server_label"), "readonly": config.is_readonly(conf)}


@app.after_request
def record_access(response):
    # 画面を見た記録を残す。引っ越し中は書かない。記録の失敗で、画面を壊さない
    if request.endpoint in ("index", "show_order") and not config.is_readonly(config.load()):
        try:
            with transaction() as cur:
                store.log_access(cur, request.path, response.status_code)
        except Exception:
            app.logger.warning("アクセスの記録に失敗しました")
    return response


# ---------- 画面 ----------

@app.get("/")
def index():
    with transaction() as cur:
        return render_template(
            "index.html",
            orders=store.recent_orders(cur),
            customers=store.customers(cur),
            products=store.products(cur),
            totals=store.totals(cur),
        )


@app.get("/orders/<order_no>")
def show_order(order_no):
    with transaction() as cur:
        return render_template("order.html", order=store.get_order(cur, order_no))


@app.post("/orders")
def create_order():
    ensure_writable()
    try:
        customer_id, product_id = int(request.form["customer_id"]), int(request.form["product_id"])
        quantity = int(request.form["quantity"])
    except (KeyError, ValueError):
        raise store.Invalid("入力の形が正しくありません")
    with transaction() as cur:
        order_no = store.create_order(cur, customer_id, [(product_id, quantity)], request.form.get("memo", ""))
    return redirect(url_for("show_order", order_no=order_no))


@app.post("/orders/<order_no>/advance")
def advance_order(order_no):
    ensure_writable()
    with transaction() as cur:
        store.advance(cur, order_no)
    return redirect(url_for("show_order", order_no=order_no))


@app.post("/orders/<order_no>/cancel")
def cancel_order(order_no):
    ensure_writable()
    with transaction() as cur:
        store.cancel(cur, order_no)
    return redirect(url_for("index"))


@app.post("/orders/<order_no>/files")
def upload_file(order_no):
    ensure_writable()
    upload = request.files.get("file")
    extension = (upload.filename or "").rsplit(".", 1)[-1].lower() if upload else ""
    if extension not in ALLOWED_EXTENSIONS:
        raise store.Invalid("添付できるのは txt・png・jpg・pdf です")
    data = upload.read()
    stored_name = f"{secrets.token_hex(12)}.{extension}"  # 人が付けた名前は、保存には使わない
    with transaction() as cur:
        store.add_attachment(cur, order_no, stored_name, upload.filename[:200], len(data))
        # 新しい名前のファイルを、先頭から順に 1 回だけ書く（S3 をフォルダに見せるしくみでも動く書き方）
        with open(os.path.join(config.load()["app"]["files_dir"], stored_name), "xb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
    return redirect(url_for("show_order", order_no=order_no))


@app.get("/files/<stored_name>")
def download_file(stored_name):
    if not re.fullmatch(r"[0-9a-f]{24}\.[a-z]{3,4}", stored_name):
        abort(404)
    with transaction() as cur:
        found = store.find_attachment(cur, stored_name)
    path = os.path.join(config.load()["app"]["files_dir"], stored_name)
    if not os.path.exists(path):
        abort(404)
    return send_file(path, as_attachment=True, download_name=found["original_name"])


# ---------- 道具（probe.py・traffic.py）が使う入口 ----------

@app.get("/api/status")
def status():
    """どちらのサーバーが答えたか、いま書き込めるか。引っ越し当日に、これを 1 秒ごとに見る"""
    conf = config.load()
    try:
        with transaction() as cur:
            last_id = store.totals(cur)["last_id"]
        database = "ok"
    except Exception:
        app.logger.exception("DB につながりません")
        last_id, database = None, "error"
    writable = database == "ok" and not config.is_readonly(conf)
    return jsonify(server=conf["app"]["server_label"], database=database, writable=writable, last_id=last_id)


@app.post("/api/orders")
def api_create():
    ensure_writable()
    body = request.get_json()
    items = [(int(i["product_id"]), int(i["quantity"])) for i in body["items"]]
    with transaction() as cur:
        order_no = store.create_order(cur, int(body["customer_id"]), items, str(body.get("memo", "")))
    return jsonify(order_no=order_no), 201


@app.get("/api/orders/<order_no>")
def api_get(order_no):
    with transaction() as cur:
        order = store.get_order(cur, order_no)
    return jsonify(order_no=order["order_no"], status=order["status"], items=len(order["items"]))


@app.post("/api/orders/<order_no>/advance")
def api_advance(order_no):
    ensure_writable()
    with transaction() as cur:
        return jsonify(status=store.advance(cur, order_no))


@app.post("/api/orders/<order_no>/cancel")
def api_cancel(order_no):
    ensure_writable()
    with transaction() as cur:
        store.cancel(cur, order_no)
    return jsonify(status="canceled")


# ---------- エラー ----------

def _error(message, code):
    if request.path.startswith("/api/"):
        return jsonify(error=message), code
    return render_template("error.html", message=message), code


@app.errorhandler(store.NotFound)
@app.errorhandler(404)
def not_found(_):
    return _error("見つかりませんでした", 404)


@app.errorhandler(store.Invalid)
def invalid(error):
    return _error(str(error), 400)


@app.errorhandler(503)
def maintenance(_):
    return _error("ただいま引っ越しの作業中です。見ることはできますが、登録や変更はできません", 503)
