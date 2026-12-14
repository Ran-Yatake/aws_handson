"""プライベートホストゾーンの名前を、VPC の中から引いて答える「DNS の確認役」。

学生の PC からは、プライベートホストゾーン（minamo-drill.internal）の名前は引けません。
そこで、VPC の中の Lambda が名前を引き、「いま DNS がどちらを指しているか」を返します。

入力（省略可）: {"name": "api.minamo-drill.internal"}
出力: {"name": ..., "canonical": "xxxx.execute-api.ap-northeast-1.amazonaws.com", "region": "ap-northeast-1", ...}
"""
import os
import socket
import time

RECORD_NAME = os.environ.get("RECORD_NAME", "api.minamo-drill.internal")


def _region_of(host: str) -> str:
    # 例: abc123.execute-api.ap-northeast-3.amazonaws.com → ap-northeast-3
    parts = host.split(".")
    if "execute-api" in parts:
        i = parts.index("execute-api")
        if i + 1 < len(parts):
            return parts[i + 1]
    return "unknown"


def handler(event, context):
    name = (event or {}).get("name") or RECORD_NAME
    started = time.time()
    try:
        canonical, aliases, addresses = socket.gethostbyname_ex(name)
    except OSError as e:
        return {"name": name, "ok": False, "error": str(e)}
    return {
        "name": name,
        "ok": True,
        "canonical": canonical,          # CNAME をたどった先の名前
        "aliases": aliases,
        "addresses": addresses[:4],
        "region": _region_of(canonical),
        "elapsedMs": int((time.time() - started) * 1000),
    }
