"""Flink の Kinesis コネクタ（JAR ファイル）を Maven Central からダウンロードして flink/lib/ に置く。

PyFlink のアプリは Python だけでは Kinesis を読み書きできないため、Java で書かれた
「コネクタ」を zip に同梱する必要がある（02 章）。

使い方（tools フォルダで）:
    python download_connector.py
"""

import hashlib
import sys
import urllib.request
from pathlib import Path

GROUP = "org/apache/flink"
ARTIFACT = "flink-sql-connector-aws-kinesis-streams"
VERSION = "5.1.0-1.20"  # コネクタ 5.1.0 の Flink 1.20 用
EXPECTED_SHA1 = "fda5b2ec9b0e4c09397bcd93069c721b21e0b078"  # Maven Central が公開している SHA-1

FILE_NAME = f"{ARTIFACT}-{VERSION}.jar"
URL = f"https://repo1.maven.org/maven2/{GROUP}/{ARTIFACT}/{VERSION}/{FILE_NAME}"
DEST = Path(__file__).resolve().parent.parent / "flink" / "lib" / FILE_NAME


def sha1_of(path):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    if DEST.exists() and sha1_of(DEST) == EXPECTED_SHA1:
        print(f"ダウンロード済みです: {DEST}")
        return

    DEST.parent.mkdir(parents=True, exist_ok=True)
    print(f"ダウンロード中: {URL}")
    tmp = DEST.with_suffix(".part")
    with urllib.request.urlopen(URL, timeout=60) as res, open(tmp, "wb") as out:
        while chunk := res.read(1024 * 1024):
            out.write(chunk)

    # ファイルが壊れていないか（すり替えられていないか）をハッシュ値で確認する
    actual = sha1_of(tmp)
    if actual != EXPECTED_SHA1:
        tmp.unlink()
        sys.exit(f"SHA-1 が一致しません（期待値 {EXPECTED_SHA1}、実際 {actual}）。もう一度実行してください。")

    tmp.replace(DEST)
    print(f"保存しました: {DEST}（{DEST.stat().st_size / 1024 / 1024:.1f} MB）")


if __name__ == "__main__":
    main()
