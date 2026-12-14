"""ギャラリーの API と、S3 への直接アップロードを Python から行うための部品。

画面（web/js/app.js）と同じ手順を、標準ライブラリ（urllib）だけで行う:
  1. POST /api/uploads で、署名付き URL（POST ポリシー）を受け取る
  2. そのフォームの値 + ファイルを、S3 に multipart/form-data で POST する
  3. GET /api/images/{imageId} で、状態が変わるのを待つ（ポーリング）
"""
import json
import mimetypes
import secrets
import time
import urllib.error
import urllib.request
from pathlib import Path

import stack_outputs

# 処理が終わった状態（これ以上は変わらない）
FINAL_STATUSES = {"PUBLISHED", "REJECTED", "FAILED"}


def api_url() -> str:
    return stack_outputs.get("ApiUrl").rstrip("/")


def call(method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(api_url() + path, data=data, method=method)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=15) as res:
            return res.status, json.loads(res.read() or b"{}")
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return e.code, json.loads(raw)
        except json.JSONDecodeError:
            return e.code, {"raw": raw.decode("utf-8", "replace")}


def create_upload(title: str, owner: str, content_type: str, size: int | None = None, test_mode: str = "none") -> dict:
    status, body = call("POST", "/api/uploads", {
        "title": title, "owner": owner, "contentType": content_type, "size": size, "testMode": test_mode,
    })
    if status != 201:
        raise RuntimeError(f"{status} {body.get('message', body)}")
    return body


def build_form(fields: dict, data: bytes, filename: str) -> tuple[bytes, str]:
    """multipart/form-data の本文を作る。S3 の決まりで、file は必ず最後のフィールドにする。"""
    boundary = "----imagepipeline" + secrets.token_hex(8)
    parts = []
    for name, value in fields.items():
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode("utf-8"))
    content_type = fields.get("Content-Type", "application/octet-stream")
    parts.append(
        f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{filename}"\r\n'
        f"Content-Type: {content_type}\r\n\r\n".encode("utf-8")
    )
    parts.append(data)
    parts.append(f"\r\n--{boundary}--\r\n".encode("utf-8"))
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def post_to_s3(upload: dict, data: bytes, filename: str) -> tuple[int, str]:
    body, content_type = build_form(upload["fields"], data, filename)
    req = urllib.request.Request(upload["url"], data=body, method="POST")
    req.add_header("Content-Type", content_type)
    try:
        with urllib.request.urlopen(req, timeout=60) as res:
            return res.status, res.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def s3_error_code(text: str) -> str:
    # S3 のエラーは XML で返る: <Error><Code>EntityTooLarge</Code>...
    if "<Code>" in text:
        return text.split("<Code>")[1].split("</Code>")[0]
    return "?"


def get_image(image_id: str) -> dict:
    status, body = call("GET", f"/api/images/{image_id}")
    if status != 200:
        raise RuntimeError(f"{status} {body.get('message', body)}")
    return body


def wait_until_final(image_id: str, timeout_sec: int = 120, interval: float = 2.0) -> dict:
    """状態が変わるたびに表示しながら、終わるまで待つ。"""
    last = None
    started = time.time()
    while True:
        info = get_image(image_id)
        status = info.get("status")
        if status != last:
            extra = []
            if info.get("labels"):
                extra.append("labels=" + ",".join(info["labels"]))
            if info.get("reason"):
                extra.append("reason=" + info["reason"])
            if info.get("errorName"):
                extra.append("error=" + info["errorName"])
            print(f"  {time.time() - started:5.1f} 秒  {status}  {' '.join(extra)}")
            last = status
        if status in FINAL_STATUSES:
            return info
        if status == "PENDING_REVIEW":
            print("  → 人の確認待ちです。python review.py list で確認できます。")
            return info
        if time.time() - started > timeout_sec:
            print("  → 時間内に終わりませんでした。Step Functions のコンソールで実行を確認してください。")
            return info
        time.sleep(interval)


def upload_bytes(data: bytes, filename: str, title: str, owner: str = "tools", test_mode: str = "none",
                 content_type: str | None = None, declared_size: int | None = None, wait: bool = True) -> str | None:
    content_type = content_type or mimetypes.guess_type(filename)[0] or "application/octet-stream"
    size = len(data) if declared_size is None else declared_size
    print(f"[1] 署名付き URL をもらう: {filename}（{len(data):,} バイト, {content_type}, testMode={test_mode}）")
    try:
        up = create_upload(title, owner, content_type, size, test_mode)
    except RuntimeError as e:
        print(f"    → API で断られました: {e}")
        return None
    image_id = up["imageId"]
    print(f"    imageId={image_id}  key={up['key']}  有効期限={up['expiresIn']} 秒")
    print("[2] S3 に直接アップロードする（POST ポリシー）")
    status, text = post_to_s3(up["upload"], data, filename)
    if status not in (200, 201, 204):
        print(f"    → S3 が {status} を返しました（{s3_error_code(text)}）。アップロードされていません。")
        return image_id
    print(f"    → {status}（成功）")
    if wait:
        print("[3] 状態が変わるのを待つ（ポーリング）")
        wait_until_final(image_id)
    return image_id


def upload_file(path: Path, title: str, owner: str = "tools", test_mode: str = "none", wait: bool = True) -> str | None:
    return upload_bytes(path.read_bytes(), path.name, title, owner, test_mode, wait=wait)
