"""架空の領収書・請求書・経費精算書の画像 / PDF を作る（02 章）。

    python make_samples.py              # tools/samples/ に 11 個のファイルと answers.json を作る
    python make_samples.py --font C:/Windows/Fonts/meiryo.ttc   # フォントを指定する

- 店名・会社名・人名・住所・電話番号・登録番号は、すべて架空のものです。
- 日付は「今日」を基準に作ります（期限切れ・期限超過のパターンが、いつ実行しても成り立つように）。
- 手書き風・傾き・かすれ・金額の誤りなど、ルールや人の確認が働くパターンを、わざと入れています。
- answers.json に「正解」（書類に書いた値）と、申請のときに入れる内容・期待する結果を書き出します。
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
except ImportError:
    sys.exit("Pillow がありません。venv を有効にして pip install -r requirements.txt を実行してください（02 章）。")

OUT_DIR = Path(__file__).resolve().parent / "samples"
JST = timezone(timedelta(hours=9))
random.seed(20261208)  # 何回作っても同じ見た目になるように

# 日本語のフォントを探す場所（Windows → Mac → Linux の順）
GOTHIC_FONTS = [
    "C:/Windows/Fonts/YuGothM.ttc", "C:/Windows/Fonts/YuGothR.ttc", "C:/Windows/Fonts/meiryo.ttc",
    "C:/Windows/Fonts/BIZ-UDGothicR.ttc", "C:/Windows/Fonts/msgothic.ttc",
    "/System/Library/Fonts/ヒラギノ角ゴシック W3.ttc", "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/google-noto-cjk/NotoSansCJK-Regular.ttc", "/usr/share/fonts/truetype/fonts-japanese-gothic.ttf",
]
# 手書き風（教科書体など）。なければゴシック体で、文字の位置と傾きをばらつかせる
HAND_FONTS = [
    "C:/Windows/Fonts/UDDigiKyokashoN-R.ttc", "C:/Windows/Fonts/UDDigiKyokashoN-B.ttc",
    "/System/Library/Fonts/Klee.ttc", "/System/Library/Fonts/Supplemental/Klee.ttc",
]

INK = (25, 25, 30)
BLUE_INK = (30, 50, 140)
HOSHIMAME = "株式会社ほしまめ工房"


# ------------------------------------------------------------
# フォント
# ------------------------------------------------------------
def find_font(candidates: list[str], explicit: str | None = None) -> str | None:
    if explicit:
        if not Path(explicit).exists():
            sys.exit(f"指定したフォントが見つかりません: {explicit}")
        return explicit
    for c in candidates:
        if Path(c).exists():
            return c
    return None


class Fonts:
    def __init__(self, explicit: str | None):
        self.gothic_path = find_font(GOTHIC_FONTS, explicit)
        if not self.gothic_path:
            sys.exit(
                "日本語のフォントが見つかりませんでした。\n"
                "  Windows: C:/Windows/Fonts に Yu Gothic・Meiryo・MS Gothic のどれかがあるか確認してください。\n"
                "  Mac / Linux: Hiragino や Noto Sans CJK を入れてください。\n"
                "  フォントのファイルを直接指定することもできます: python make_samples.py --font <フォントのパス>"
            )
        self.hand_path = find_font(HAND_FONTS) or self.gothic_path
        self.hand_is_real = self.hand_path != self.gothic_path
        self._cache: dict = {}

    def get(self, size: int, hand: bool = False):
        key = (size, hand)
        if key not in self._cache:
            self._cache[key] = ImageFont.truetype(self.hand_path if hand else self.gothic_path, size)
        return self._cache[key]


# ------------------------------------------------------------
# 紙に文字を並べる道具
# ------------------------------------------------------------
class Paper:
    def __init__(self, fonts: Fonts, width: int, height: int, margin: int = 50):
        self.fonts = fonts
        self.img = Image.new("RGB", (width, height), "white")
        self.d = ImageDraw.Draw(self.img)
        self.w, self.margin, self.y = width, margin, margin

    def text(self, s: str, size: int = 26, align: str = "left", x: int | None = None, bold: bool = False,
             fill=INK, advance: bool = True, gap: int = 12):
        font = self.fonts.get(size)
        box = self.d.textbbox((0, 0), s, font=font)
        tw = box[2] - box[0]
        if x is None:
            x = {"left": self.margin, "center": (self.w - tw) // 2, "right": self.w - self.margin - tw}[align]
        self.d.text((x, self.y), s, font=font, fill=fill)
        if bold:  # 太字の代わりに 1 px ずらして重ねる
            self.d.text((x + 1, self.y), s, font=font, fill=fill)
        if advance:
            self.y += size + gap
        return x, tw

    def row(self, left: str, right: str, size: int = 26, bold: bool = False):
        self.text(left, size, "left", advance=False, bold=bold)
        self.text(right, size, "right", bold=bold)

    def rule(self, dashed: bool = True, gap: int = 14):
        y = self.y + 4
        if dashed:
            for x in range(self.margin, self.w - self.margin, 16):
                self.d.line([(x, y), (x + 9, y)], fill=INK, width=2)
        else:
            self.d.line([(self.margin, y), (self.w - self.margin, y)], fill=INK, width=2)
        self.y += gap + 8

    def hand(self, s: str, x: int, y: int, size: int = 40, fill=BLUE_INK):
        """手書き風: 1 文字ずつ、位置・大きさ・傾きを少しずつばらつかせて書く。"""
        cx = x
        for ch in s:
            sz = size + random.randint(-3, 3)
            font = self.fonts.get(sz, hand=True)
            box = self.d.textbbox((0, 0), ch, font=font)
            cw, chh = box[2] - box[0] + 6, box[3] - box[1] + 14
            tile = Image.new("RGBA", (cw + 10, chh + 10), (255, 255, 255, 0))
            ImageDraw.Draw(tile).text((5 - box[0], 5 - box[1]), ch, font=font, fill=fill + (255,))
            tile = tile.rotate(random.uniform(-8, 8), resample=Image.BICUBIC, expand=True)
            self.img.paste(tile, (cx, y + random.randint(-4, 4)), tile)
            cx += cw - 2 + random.randint(-2, 2)
        return cx


def yen(n: int) -> str:
    return f"¥{n:,}"


def wdate(d: date) -> str:
    return f"{d.year}年{d.month:02d}月{d.day:02d}日({'月火水木金土日'[d.weekday()]})"


def add_months(d: date, months: int, day: int | None = None) -> date:
    y, m = divmod(d.month - 1 + months, 12)
    year, month = d.year + y, m + 1
    for dd in (day or d.day, 30, 29, 28):
        try:
            return date(year, month, dd)
        except ValueError:
            continue
    raise ValueError


# ------------------------------------------------------------
# 効果（傾き・かすれ・ぼけ・紙の汚れ）
# ------------------------------------------------------------
def tilt(img: Image.Image, deg: float) -> Image.Image:
    return img.rotate(deg, resample=Image.BICUBIC, expand=True, fillcolor="white")


def fade(img: Image.Image, amount: float = 0.35, specks: int = 1500) -> Image.Image:
    """感熱紙のかすれ: 全体を薄くし、白い点をまく。"""
    out = Image.blend(img, Image.new("RGB", img.size, "white"), amount)
    d = ImageDraw.Draw(out)
    for _ in range(specks):
        x, y = random.randrange(img.width), random.randrange(img.height)
        r = random.choice((1, 1, 2))
        d.ellipse([x, y, x + r, y + r], fill="white")
    return out


def blur(img: Image.Image, radius: float = 0.8) -> Image.Image:
    return img.filter(ImageFilter.GaussianBlur(radius))


def stain(img: Image.Image) -> Image.Image:
    """紙の汚れ（薄い灰色の影）。"""
    over = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(over)
    for _ in range(3):
        x, y = random.randrange(img.width), random.randrange(img.height)
        r = random.randint(60, 140)
        d.ellipse([x - r, y - r, x + r, y + r], fill=(160, 150, 120, 28))
    return Image.alpha_composite(img.convert("RGBA"), over).convert("RGB")


# ------------------------------------------------------------
# 書類を描く
# ------------------------------------------------------------
def receipt(fonts: Fonts, *, shop: str, branch: str, addr: str, tel: str, reg: str | None, day: date,
            time_s: str, items: list[tuple[str, int, int]], tax_rate: int = 10, printed_total: int | None = None,
            title: str = "領収書", payment: str = "現金") -> tuple[Image.Image, dict]:
    """レシート型の領収書。items は (品名, 数量, 単価・税込)。"""
    height = 560 + 46 * len(items) + (40 if reg else 0)
    p = Paper(fonts, 720, height, margin=46)
    p.text(title, 40, "center", bold=True, gap=18)
    p.text(shop, 30, "center", bold=True)
    p.text(branch, 24, "center")
    p.text(addr, 20, "center", gap=6)
    p.text(tel, 20, "center")
    if reg:
        p.text(f"登録番号 {reg}", 20, "center")
    p.rule()
    p.row(wdate(day), time_s, 22)
    p.text(f"{HOSHIMAME} 様", 22)
    p.rule()
    amounts = []
    for name, qty, unit in items:
        amt = qty * unit
        amounts.append(amt)
        p.row(f"{name}  {qty}点 × {unit:,}" if qty > 1 else name, yen(amt), 24)
    p.rule()
    real_total = sum(amounts)
    total = real_total if printed_total is None else printed_total
    tax = round(real_total * tax_rate / (100 + tax_rate))
    p.row("合計", yen(total), 32, bold=True)
    p.row(f"(内消費税等 {tax_rate}%)", yen(tax), 22)
    p.row(f"お預り（{payment}）", yen(total), 22)
    p.rule()
    p.text("上記正に領収いたしました", 20, "center")
    answer = {"doc_type": "receipt", "vendor": f"{shop} {branch}".strip(), "date": day.isoformat(),
              "total": total, "tax": tax, "registration_number": reg, "items": len(items)}
    return p.img, answer


def taxi_receipt(fonts: Fonts, *, day: date, fare: int) -> tuple[Image.Image, dict]:
    """手書きの領収書（タクシー）。金額と日付が手書き風。"""
    p = Paper(fonts, 900, 560, margin=50)
    p.d.rectangle([20, 20, 880, 540], outline=(150, 60, 60), width=4)
    p.y = 46
    p.text("領 収 書", 44, "center", bold=True, fill=(150, 60, 60), gap=30)
    p.text(f"{HOSHIMAME}　様", 28, x=70)
    # 金額の欄（手書き）
    p.d.rectangle([140, 190, 760, 270], outline=(150, 60, 60), width=3)
    p.text("金額", 24, x=160, advance=False)
    p.y = 200
    p.hand(f"¥{fare:,}-", 300, 200, size=52)
    p.y = 290
    p.text("但し　タクシー運賃として", 24, x=140, gap=20)
    p.text("日付", 24, x=140, advance=False)
    p.hand(f"{day.year}年{day.month}月{day.day}日", 230, p.y - 6, size=34)
    p.y += 60
    p.text("つばめ交通株式会社", 28, x=480, bold=True)
    p.text("星見台営業所　TEL 000-0000-0204", 20, x=480)
    p.text("登録番号 T0345678901234", 20, x=480)
    p.d.ellipse([780, 400, 850, 470], outline=(200, 40, 40), width=3)  # 社印（中身はなし）
    answer = {"doc_type": "receipt", "vendor": "つばめ交通株式会社", "date": day.isoformat(), "total": fare,
              "tax": None, "registration_number": "T0345678901234", "items": 1}
    return p.img, answer


def invoice(fonts: Fonts, *, no: str, day: date, items: list[tuple[str, int, int]], due: date) -> tuple[Image.Image, dict]:
    """A4 の請求書（表つき）。items は (品名, 数量, 単価・税抜)。"""
    W, H = 1240, 1754  # A4 を 150 dpi で
    p = Paper(fonts, W, H, margin=100)
    p.y = 90
    p.text("請 求 書", 56, "center", bold=True, gap=40)
    p.text(f"請求書番号 {no}", 24, "right", advance=False)
    p.text(f"{HOSHIMAME}　御中", 34, bold=True, gap=8)
    p.d.line([(100, p.y + 6), (640, p.y + 6)], fill=INK, width=2)
    p.y += 30
    p.text(f"発行日 {day.year}年{day.month}月{day.day}日", 24, "right")
    subtotal = sum(q * u for _, q, u in items)
    tax = subtotal // 10
    total = subtotal + tax
    p.text("下記のとおりご請求申し上げます。", 24, gap=20)
    p.text(f"ご請求金額　{yen(total)}（税込）", 40, bold=True, gap=30)
    # 発行元
    yy = 330
    for s, sz in [("ひかり電機サプライ株式会社", 28), ("〒000-0000 星見台市港町 4-5-6", 20),
                  ("TEL 000-0000-0310", 20), ("登録番号 T0456789012345", 20)]:
        p.d.text((760, yy), s, font=fonts.get(sz), fill=INK)
        yy += sz + 12
    # 明細の表（罫線つき → Textract の TABLES で表として読める）
    cols = [100, 600, 740, 920, 1140]
    heads = ["品名", "数量", "単価", "金額"]
    top, rh = 600, 64
    rows = [heads] + [[n, str(q), f"{u:,}", f"{q * u:,}"] for n, q, u in items]
    for r, cells in enumerate(rows):
        y0 = top + r * rh
        if r == 0:
            p.d.rectangle([cols[0], y0, cols[-1], y0 + rh], fill=(230, 235, 245))
        for c, val in enumerate(cells):
            font = fonts.get(26)
            box = p.d.textbbox((0, 0), val, font=font)
            tw = box[2] - box[0]
            x = cols[c] + 16 if c == 0 else cols[c + 1] - 16 - tw
            p.d.text((x, y0 + 16), val, font=font, fill=INK)
    bottom = top + len(rows) * rh
    for r in range(len(rows) + 1):
        p.d.line([(cols[0], top + r * rh), (cols[-1], top + r * rh)], fill=INK, width=2)
    for x in cols:
        p.d.line([(x, top), (x, bottom)], fill=INK, width=2)
    # 小計・税・合計
    y = bottom + 30
    for label, val, sz in [("小計", subtotal, 26), ("消費税（10%）", tax, 26), ("合計", total, 32)]:
        p.d.text((740, y), label, font=fonts.get(sz), fill=INK)
        s = yen(val)
        box = p.d.textbbox((0, 0), s, font=fonts.get(sz))
        p.d.text((1124 - (box[2] - box[0]), y), s, font=fonts.get(sz), fill=INK)
        y += sz + 26
    p.d.text((100, y + 60), f"お支払期限　{due.year}年{due.month}月{due.day}日", font=fonts.get(24), fill=INK)
    p.d.text((100, y + 100), "お振込先　星見台銀行 本店 普通 0000000（架空）", font=fonts.get(24), fill=INK)
    answer = {"doc_type": "invoice", "vendor": "ひかり電機サプライ株式会社", "date": day.isoformat(), "total": total,
              "tax": tax, "registration_number": "T0456789012345", "items": len(items)}
    return p.img, answer


def claim_form(fonts: Fonts, *, day: date, applicant: str, rows: list[tuple[date, str, str, int]]) -> tuple[Image.Image, dict]:
    """社内の経費精算書（交通費）。表の中は手書き風。"""
    W, H = 1240, 1000
    p = Paper(fonts, W, H, margin=80)
    p.y = 60
    p.text("経費精算書（外出の交通費）", 44, "center", bold=True, gap=30)
    p.text(f"作成日　{day.year}年{day.month}月{day.day}日", 24, "right", gap=10)
    p.text(f"所属　開発部　　申請者　{applicant}", 26, gap=30)
    cols = [80, 300, 720, 900, 1160]
    heads = ["日付", "区間", "交通機関", "金額"]
    top, rh = 260, 70
    for r in range(len(rows) + 2):
        p.d.line([(cols[0], top + r * rh), (cols[-1], top + r * rh)], fill=INK, width=2)
    for x in cols:
        p.d.line([(x, top), (x, top + (len(rows) + 1) * rh)], fill=INK, width=2)
    for c, h in enumerate(heads):
        p.d.text((cols[c] + 14, top + 18), h, font=fonts.get(26), fill=INK)
    for r, (d, route, mode, fare) in enumerate(rows, start=1):
        y0 = top + r * rh + 12
        p.hand(f"{d.month}/{d.day}", cols[0] + 14, y0, size=32)
        p.hand(route, cols[1] + 14, y0, size=30)
        p.hand(mode, cols[2] + 14, y0, size=30)
        p.hand(f"{fare:,}", cols[3] + 110, y0, size=32)
    total = sum(r[3] for r in rows)
    y = top + (len(rows) + 1) * rh + 30
    p.d.text((720, y), "合計", font=fonts.get(32), fill=INK)
    p.d.text((900, y), yen(total), font=fonts.get(32), fill=INK)
    p.d.text((80, y + 100), "※ 定期券の区間は含めていません（経費精算手順書 M-01 4.1）", font=fonts.get(20), fill=INK)
    answer = {"doc_type": "claim_form", "vendor": applicant, "date": day.isoformat(), "total": total,
              "tax": None, "registration_number": None, "items": len(rows)}
    return p.img, answer


# ------------------------------------------------------------
# 作るもの一覧
# ------------------------------------------------------------
def build(fonts: Fonts) -> list[dict]:
    today = datetime.now(JST).date()
    ok_day = max(date(today.year, today.month, 1), today - timedelta(days=3))  # 今月の日付（期限内）
    late_day = add_months(today, -2, day=15)       # 2 か月前の 15 日（期限は過ぎたが 3 か月以内）
    expired_day = add_months(today, -4)            # 4 か月前（3 か月を過ぎた）
    samples = []

    def add(file, desc, img, answer, claim, expect, codes, practice=False):
        path = OUT_DIR / file
        if file.endswith(".pdf"):
            img.save(path, "PDF", resolution=150.0)
        elif file.endswith(".jpg"):
            img.save(path, "JPEG", quality=88)
        else:
            img.save(path, "PNG", optimize=True)
        samples.append({"file": file, "description": desc, "answer": answer, "claim": claim,
                        "expect": expect, "expectCodes": codes, "bytes": path.stat().st_size, "practice": practice})

    shop_ok = dict(shop="文具のこまち", branch="星見台駅前店", addr="星見台市中央 1-2-3（架空）",
                   tel="TEL 000-0000-0101", reg="T0123456789012")
    ok_items = [("ボールペン（黒）", 2, 165), ("ノート A5", 3, 220), ("クリアファイル 10枚", 1, 440), ("付せん", 2, 275)]

    # 0. 練習用（03・04 章で 1 件ずつ申請する。scenarios.py は申請しない＝二重提出にならない）
    img, ans = receipt(fonts, shop="まめ書店", branch="星見台駅ビル店", addr="星見台市中央 5-6（架空）",
                       tel="TEL 000-0000-0100", reg="T0890123456789", day=ok_day, time_s="11:05",
                       items=[("はじめてのPython", 1, 2860)])
    add("00_practice_receipt.png", "練習用：書籍のレシート（03 章）", img, ans,
        {"category": "books", "purpose": "チームで読む入門書"}, "AUTO_APPROVE", [], practice=True)
    img, ans = taxi_receipt(fonts, day=ok_day, fare=2680)
    add("00_practice_taxi.jpg", "練習用：手書き・かすれのタクシーの領収書（04 章。理由は書いてある）",
        blur(fade(stain(tilt(img, 1.5)), 0.25, 2500), 0.9), ans,
        {"category": "transport", "purpose": "22時以降に業務が終わったため帰宅に利用"}, "REVIEW", ["LOW_CONFIDENCE"],
        practice=True)

    # 1. きれいな領収書 → 自動承認
    img, ans = receipt(fonts, **shop_ok, day=ok_day, time_s="14:32", items=ok_items)
    add("01_receipt_ok.png", "きれいなレシート（消耗品・1 万円未満）", img, ans,
        {"category": "supplies", "purpose": "チームの文房具の補充"}, "AUTO_APPROVE", [])
    ok_img = img

    # 2. 少し傾いた書籍の領収書 → 自動承認
    img, ans = receipt(fonts, shop="ほんの森書房", branch="月見坂店", addr="月見坂市本町 7-8（架空）",
                       tel="TEL 000-0000-0102", reg="T0234567890123", day=ok_day, time_s="18:05",
                       items=[("はじめてのクラウド設計", 1, 3080), ("データ分析入門", 1, 2750)])
    add("02_receipt_books_tilt.png", "少し傾いて撮った書籍の領収書", tilt(img, 2.5), ans,
        {"category": "books", "purpose": "部署で共有する技術書"}, "AUTO_APPROVE", [])

    # 3. 手書き・かすれのタクシーの領収書・理由なし → 人の確認
    img, ans = taxi_receipt(fonts, day=ok_day, fare=3240)
    add("03_receipt_taxi_hand.jpg", "手書き・かすれ・ぼけのタクシーの領収書（目的に理由なし）",
        blur(fade(stain(tilt(img, -1.5)), 0.25, 2500), 0.9), ans,
        {"category": "transport", "purpose": "お客さま先への移動"}, "REVIEW", ["TAXI_REASON"])

    # 4. 交際費の上限超過 → 人の確認
    img, ans = receipt(fonts, shop="和ダイニング 月あかり", branch="", addr="星見台市南町 2-11（架空）",
                       tel="TEL 000-0000-0103", reg="T0567890123456", day=ok_day, time_s="21:10",
                       items=[("おまかせコース", 4, 5000), ("ソフトドリンク", 8, 550)])
    add("04_receipt_dinner.png", "交際費（4 人で 24,400 円 = 1 人 6,100 円）", img, ans,
        {"category": "entertainment", "purpose": "お客さま（架空の取引先 2 名）との打ち合わせ後の会食", "attendees": 4,
         "preApproved": True}, "REVIEW", ["OVER_LIMIT"])

    # 5. 合計の印字が明細と合わない → 人の確認
    img, ans = receipt(fonts, shop="パソコン小物のまめでんき", branch="星見台店", addr="星見台市中央 3-1（架空）",
                       tel="TEL 000-0000-0105", reg="T0678901234567", day=ok_day, time_s="12:48",
                       items=[("USBメモリ 32GB", 2, 1320), ("マウスパッド", 1, 660), ("ケーブルタイ", 1, 660)],
                       printed_total=3690)
    add("05_receipt_total_mismatch.png", "明細の合計（3,960 円）と合計の印字（3,690 円）が合わない", img, ans,
        {"category": "supplies", "purpose": "検証用の周辺機器"}, "REVIEW", ["TOTAL_MISMATCH"])

    # 6. 期限を過ぎた（2 か月前）→ 人の確認（遅延理由書）
    img, ans = receipt(fonts, shop="ほんの森書房", branch="月見坂店", addr="月見坂市本町 7-8（架空）",
                       tel="TEL 000-0000-0102", reg="T0234567890123", day=late_day, time_s="10:20",
                       items=[("業界レポート", 1, 4400)])
    add("06_receipt_late.png", f"申請の期限を過ぎた領収書（{late_day}）", img, ans,
        {"category": "books", "purpose": "部署で共有する業界レポート"}, "REVIEW", ["LATE"])

    # 7. 3 か月を過ぎた → 自動で差し戻し
    img, ans = receipt(fonts, shop="そらネットレンタル", branch="空港カウンター", addr="星見台空港 第 1 ターミナル（架空）",
                       tel="TEL 000-0000-0107", reg="T0789012345678", day=expired_day, time_s="09:15",
                       items=[("レンタルWi-Fi 3日間", 1, 2970)])
    add("07_receipt_expired.png", f"使った日から 3 か月を過ぎた領収書（{expired_day}）", img, ans,
        {"category": "communication", "purpose": "展示会での出先の通信"}, "AUTO_RETURN", ["EXPIRED"])

    # 8. 5 万円以上の物品（PDF の請求書）→ 人の確認（備品申請の対象）
    img, ans = invoice(fonts, no="HK-2026-0412", day=ok_day, due=add_months(ok_day, 1),
                       items=[("27インチ モニター", 2, 24900)])
    add("08_invoice_monitor.pdf", "モニター 2 台の請求書（PDF・5 万円以上）", img, ans,
        {"category": "supplies", "purpose": "開発用のモニター", "preApproved": True}, "REVIEW", ["EQUIPMENT"])

    # 9. 1 万円以上・事前承認あり（PDF の請求書）→ 自動承認
    img, ans = invoice(fonts, no="HK-2026-0413", day=ok_day, due=add_months(ok_day, 1),
                       items=[("HDMIケーブル 2m", 5, 1600), ("USB-C ハブ", 1, 3000)])
    add("09_invoice_cable.pdf", "ケーブル類の請求書（PDF・1 万円以上・事前承認あり）", img, ans,
        {"category": "supplies", "purpose": "会議室のケーブルの交換", "preApproved": True}, "AUTO_APPROVE", [])

    # 10. 経費精算書（表の中が手書き風）→ 自動承認
    d1, d2, d3 = (max(date(today.year, today.month, 1), today - timedelta(days=k)) for k in (5, 4, 3))
    img, ans = claim_form(fonts, day=ok_day, applicant="星野 まめ子",
                          rows=[(d1, "星見台 → 月見坂", "電車", 340), (d2, "月見坂 → 港町", "バス", 420),
                                (d3, "港町 → 星見台", "電車", 520)])
    add("10_claim_form_transport.png", "社内の経費精算書（交通費・表の中は手書き風）", img, ans,
        {"category": "transport", "purpose": "お客さま先 3 か所への訪問"}, "AUTO_APPROVE", [])

    # 11. 1 と同じ領収書を撮り直した（ファイルは違うが中身は同じ）→ 人の確認（二重申請の疑い）
    first = next(x for x in samples if x["file"].startswith("01_"))
    add("11_receipt_ok_rescan.jpg", "1 と同じレシートを撮り直したもの（二重申請の疑い）",
        blur(tilt(ok_img, -3.0), 0.5), dict(first["answer"]),
        {"category": "supplies", "purpose": "チームの文房具の補充"}, "REVIEW", ["DUPLICATE_SUSPECT"])
    return samples


def main():
    parser = argparse.ArgumentParser(description="架空の経費の書類を作る")
    parser.add_argument("--font", help="日本語のフォントのファイル（.ttc / .ttf / .otf）")
    parser.add_argument("--out", help="出力先のフォルダ（省略すると tools/samples）")
    args = parser.parse_args()
    global OUT_DIR
    if args.out:
        OUT_DIR = Path(args.out)
    fonts = Fonts(args.font)
    OUT_DIR.mkdir(exist_ok=True)
    print(f"フォント: {fonts.gothic_path}")
    print(f"手書き風: {fonts.hand_path}" + ("" if fonts.hand_is_real else "（手書き風のフォントがないので、ゴシック体をばらつかせます）"))
    samples = build(fonts)
    (OUT_DIR / "answers.json").write_text(json.dumps(samples, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n{OUT_DIR} に作りました:")
    for s in samples:
        print(f"  {s['file']:32} {s['bytes'] / 1024:7.1f} KB  期待: {s['expect']:12} {s['description']}")
    print("\n※ 00_ で始まる 2 つは練習用（03・04 章で 1 件ずつ申請する）。scenarios.py は 01〜11 だけを申請します。")
    print("\n※ 12 番目の申請（1 と同じファイルをもう一度出す = 自動で差し戻し）は、scenarios.py が 01 を 2 回送って試します。")


if __name__ == "__main__":
    main()
