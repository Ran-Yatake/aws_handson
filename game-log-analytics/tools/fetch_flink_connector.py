"""Flink アプリに同梱する Kinesis コネクタ（JAR ファイル）を Maven Central からダウンロードする。

PyFlink のアプリは、Kinesis に読み書きするための Java のライブラリ（コネクタ）を必要とする。
このスクリプトは、Apache Flink 公式のコネクタを Maven Central（Java のライブラリの公式配布サイト）から
flink/lib/ にダウンロードし、Maven Central が公開している SHA-1 と一致するかを確かめる。

使い方:
    python fetch_flink_connector.py
"""

import hashlib
import pathlib
import urllib.request

GROUP = "org/apache/flink"
ARTIFACT = "flink-sql-connector-aws-kinesis-streams"
VERSION = "5.0.0-1.20"  # コネクタ 5.0.0（Flink 1.20 用）
JAR_NAME = f"{ARTIFACT}-{VERSION}.jar"
BASE_URL = f"https://repo1.maven.org/maven2/{GROUP}/{ARTIFACT}/{VERSION}/{JAR_NAME}"

LIB_DIR = pathlib.Path(__file__).resolve().parent.parent / "flink" / "lib"


def main():
    dest = LIB_DIR / JAR_NAME
    LIB_DIR.mkdir(parents=True, exist_ok=True)

    expected = urllib.request.urlopen(BASE_URL + ".sha1", timeout=30).read().decode().split()[0].strip()
    if dest.exists() and sha1(dest) == expected:
        print(f"ダウンロード済みです: {dest}")
        return

    print(f"ダウンロード中: {BASE_URL}")
    tmp = dest.with_suffix(".part")
    with urllib.request.urlopen(BASE_URL, timeout=120) as resp, open(tmp, "wb") as f:
        while chunk := resp.read(1024 * 1024):
            f.write(chunk)

    actual = sha1(tmp)
    if actual != expected:
        tmp.unlink()
        raise SystemExit(f"! SHA-1 が一致しません（期待: {expected} / 実際: {actual}）。もう一度実行してください。")
    tmp.replace(dest)
    print(f"保存しました: {dest}（{dest.stat().st_size / 1024 / 1024:.1f} MB、SHA-1 OK）")


def sha1(path):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        while chunk := f.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


if __name__ == "__main__":
    main()
