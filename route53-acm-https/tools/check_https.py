"""B コースの確認：自分のドメインのサイトの HTTPS を、外から調べる（標準ライブラリだけで動く）。

調べること：
  1) http:// へのアクセスが https:// へリダイレクトされるか
  2) 証明書の名前・発行元・有効期限（残りの日数）
  3) https:// で 200 が返るか、CloudFront を通っているか

使い方:
  python check_https.py camp.example.com
"""
import argparse
import http.client
import socket
import ssl
import sys
from datetime import datetime, timezone


def days_left(not_after: str, now: datetime) -> int:
    """証明書の notAfter（例: 'Jul  1 23:59:59 2027 GMT'）までの残りの日数"""
    end = datetime.fromtimestamp(ssl.cert_time_to_seconds(not_after), tz=timezone.utc)
    return (end - now).days


def is_https_redirect(status: int, location: str, host: str) -> bool:
    return status in (301, 302, 307, 308) and location.lower().startswith(f"https://{host.lower()}")


def flatten(name) -> dict:
    """証明書の subject / issuer（入れ子のタプル）を dict にする"""
    return {k: v for rdn in name for k, v in rdn}


def main() -> int:
    p = argparse.ArgumentParser(description="独自ドメインの HTTPS を調べる")
    p.add_argument("host", help="サイトの名前（例: camp.example.com。https:// は付けない）")
    host = p.parse_args().host.strip().rstrip("/")
    ok = True

    print(f"■ 1) http://{host}/ のリダイレクト")
    try:
        conn = http.client.HTTPConnection(host, 80, timeout=10)
        conn.request("GET", "/")
        res = conn.getresponse()
        location = res.getheader("Location", "")
        good = is_https_redirect(res.status, location, host)
        ok &= good
        print(f"  {res.status}  Location: {location or 'なし'}  → {'OK' if good else 'NG：HTTPS へ移っていない'}")
        conn.close()
    except (socket.gaierror, OSError) as e:
        print(f"  NG：つながりません（{e}）。DNS のレコードを確かめてください")
        return 1

    print(f"\n■ 2) 証明書  3) https://{host}/ の応答")
    try:
        conn = http.client.HTTPSConnection(host, 443, timeout=10, context=ssl.create_default_context())
        conn.connect()
        cert = conn.sock.getpeercert()
        names = [v for k, v in cert.get("subjectAltName", ()) if k == "DNS"]
        print(f"  名前      : {', '.join(names)}")
        print(f"  発行元    : {flatten(cert['issuer']).get('organizationName', '?')}")
        print(f"  有効期限  : {cert['notAfter']}（あと {days_left(cert['notAfter'], datetime.now(timezone.utc))} 日）")
        print(f"  TLS       : {conn.sock.version()}")
        conn.request("GET", "/")
        res = conn.getresponse()
        res.read()
        ok &= res.status == 200
        print(f"  ステータス: {res.status}")
        print(f"  x-cache   : {res.getheader('x-cache', 'なし')}")
        conn.close()
    except ssl.SSLCertVerificationError as e:
        print(f"  NG：証明書を確かめられません（{e.verify_message}）")
        return 1
    except OSError as e:
        print(f"  NG：つながりません（{e}）")
        return 1

    print("\n" + ("すべて OK です。" if ok else "NG の項目があります。09 章のトラブルシューティングを見てください。"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
