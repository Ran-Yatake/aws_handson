"""watch.py・load.py・staff.py が共通で使う部品。自分のサイト以外には送らないようにする"""
import sys
from urllib.parse import urlparse


def site(url: str) -> str:
    u = urlparse(url)
    host = u.hostname or ""
    if u.scheme != "http" or not (host.endswith(".elb.amazonaws.com") or host in ("localhost", "127.0.0.1")):
        sys.exit("http://localhost:8000 か、自分の ALB（http://….elb.amazonaws.com）を指定してください。")
    return url.rstrip("/")
