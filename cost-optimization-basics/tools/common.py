"""tools/ のスクリプトで共通に使う小さな関数（AWS には接続しない）"""
import csv
import sys
import unicodedata
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
HOURS_PER_MONTH = 730  # 365 日 × 24 時間 ÷ 12 か月（AWS の見積もりでもよく使う数）

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def read_csv(name: str) -> list[dict]:
    with open(DATA / name, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def prices() -> dict[str, float]:
    """練習用の単価表。実際の料金ではないので、見積もりには公式の料金ページを使う"""
    return {r["key"]: float(r["price"]) for r in read_csv("price_sheet.csv")}


def width(s: str) -> int:
    return sum(2 if unicodedata.east_asian_width(c) in "WFA" else 1 for c in s)


def pad(s, n: int, right: bool = False) -> str:
    """全角を 2 文字分として数えて、列をそろえる"""
    s = str(s)
    space = " " * max(0, n - width(s))
    return space + s if right else s + space
