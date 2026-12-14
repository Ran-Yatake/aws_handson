"""OCR（Textract）の結果から項目を取り出す部品と、項目ごとの「信頼度」を決める部品。

- parse_ocr():        Textract の行（LINE）と表（TABLE）から、正規表現のルールで項目を取り出す（方式 A）
- field_confidence(): 生成 AI（Bedrock）が読み取った値が、OCR の文字の中に本当にあるか（裏付け）を調べ、
                      その行の OCR の信頼度を「項目の信頼度」にする（04 章）

AWS を使わない純粋な関数だけ。ocr・validate の Lambda と tools/compare.py から使う。
"""
from __future__ import annotations

import re

from expense_rules import nfkc, parse_amount, parse_date

# 「合計」の行を探す言葉（「小計」は合計ではない）
TOTAL_WORDS = ("合計", "お支払", "ご請求金額", "請求金額", "総額", "領収金額")
TAX_WORDS = ("消費税", "内税", "内消費税", "税額", "(税")
SKIP_VENDOR_WORDS = ("領収書", "領収証", "レシート", "請求書", "経費精算書", "御中", "様", "No.", "No", "日付",
                     "金額", "但し", "合計", "TEL", "登録番号")
REG_PATTERN = re.compile(r"T\s?\d{13}")
AMOUNT_PATTERN = re.compile(r"[¥￥]?\s?(\d{1,3}(?:,\d{3})+|\d+)\s*(?:円|-)?")


def compact(text) -> str:
    """比べるための形: 全角→半角、空白・カンマ・円記号を取り除く。"""
    t = nfkc(text)
    return re.sub(r"[\s,¥\\円\-ー]", "", t)


def amounts_in(text: str) -> list[int]:
    t = nfkc(text)
    out = []
    for m in AMOUNT_PATTERN.finditer(t):
        v = parse_amount(m.group(1))
        if v is not None:
            out.append(v)
    return out


# ------------------------------------------------------------
# 方式 A: OCR の文字から、ルール（正規表現）で項目を取り出す
# ------------------------------------------------------------
def parse_ocr(lines: list[dict], tables: list[list[list[str]]] | None = None) -> dict:
    """lines: [{"text": "...", "confidence": 99.1}, ...]（上から順）  tables: [[["品名","数量","金額"], ...], ...]"""
    texts = [nfkc(l.get("text")) for l in lines]
    whole = "\n".join(texts)

    # 書類の種類
    doc_type = "other"
    if "請求書" in whole:
        doc_type = "invoice"
    elif "精算書" in whole:
        doc_type = "claim_form"
    elif "領収" in whole or "レシート" in whole:
        doc_type = "receipt"

    # 日付: 最初に見つかったもの
    found_date = None
    for t in texts:
        d = parse_date(t)
        if d:
            found_date = d
            break

    # 合計: 「合計」などを含む行の金額。行に金額がなければ次の行を見る（「合計」と金額が別の行になることがある）
    total = None
    for i, t in enumerate(texts):
        if "小計" in t:
            continue
        # 手書きの領収書では「金額」だけの行の次に金額があることが多い
        if any(w in t for w in TOTAL_WORDS) or (doc_type == "receipt" and t.strip() == "金額"):
            vals = amounts_in(t) or (amounts_in(texts[i + 1]) if i + 1 < len(texts) else [])
            if vals:
                total = max(vals)
                break

    tax = None
    for t in texts:
        if any(w in t for w in TAX_WORDS):
            vals = [v for v in amounts_in(t) if v not in (8, 10)]  # 「10%」の 10 を除く
            if vals:
                tax = vals[-1]
                break

    reg = None
    m = REG_PATTERN.search(whole.replace(" ", ""))
    if m:
        reg = m.group(0).replace(" ", "")

    # 発行者: 「領収書」などの見出しではない、最初の 2 文字以上の行（とても大まかな推測）
    vendor = None
    for t in texts[:8]:
        if len(t) >= 2 and not any(w in t for w in SKIP_VENDOR_WORDS) and not parse_date(t) and not amounts_in(t):
            vendor = t
            break
    # 請求書では「〇〇株式会社」のような発行元が下のほうにあることが多い
    if doc_type == "invoice":
        for t in texts:
            if ("株式会社" in t or "有限会社" in t) and "御中" not in t:
                vendor = t
                break

    items = items_from_tables(tables or [])
    return {
        "doc_type": doc_type,
        "vendor": vendor,
        "date": found_date.isoformat() if found_date else None,
        "total": total,
        "tax": tax,
        "registration_number": reg,
        "items": items,
    }


def items_from_tables(tables: list[list[list[str]]]) -> list[dict]:
    """表の各行のうち、「最後の列が金額」で「最初の列が文字」の行を明細とみなす。"""
    items = []
    for table in tables:
        for row in table:
            if len(row) < 2:
                continue
            first = nfkc(row[0])
            last = parse_amount(row[-1])
            if last is None or not first or parse_amount(first) is not None:
                continue
            if any(w in first for w in ("合計", "小計", "消費税", "税", "品名", "摘要")):
                continue
            qty = parse_amount(row[1]) if len(row) >= 4 else None
            unit = parse_amount(row[2]) if len(row) >= 4 else None
            items.append({"name": first[:60], "quantity": qty, "unit_price": unit, "amount": last})
    return items


# ------------------------------------------------------------
# 項目の信頼度: 値が OCR の文字に「裏付け」られるか
# ------------------------------------------------------------
def date_variants(iso: str) -> list[str]:
    d = parse_date(iso)
    if not d:
        return []
    r = d.year - 2018
    forms = [
        f"{d.year}年{d.month}月{d.day}日", f"{d.year}年{d.month:02d}月{d.day:02d}日", f"{d.year}/{d.month}/{d.day}", f"{d.year}/{d.month:02d}/{d.day:02d}",
        f"{d.year}-{d.month:02d}-{d.day:02d}", f"{d.year}.{d.month}.{d.day}", f"{d.year}.{d.month:02d}.{d.day:02d}",
        f"令和{r}年{d.month}月{d.day}日", f"R{r}.{d.month}.{d.day}",
    ]
    return [compact(f) for f in forms]


def best_line_confidence(variants: list[str], lines: list[dict]) -> float | None:
    """どれかの書き方を含む行の、OCR の信頼度（いちばん高いもの）。見つからなければ None。"""
    best = None
    for line in lines:
        text = compact(line.get("text"))
        if any(v and v in text for v in variants):
            c = float(line.get("confidence") or 0)
            best = c if best is None else max(best, c)
    return best


def field_confidence(fields: dict, lines: list[dict], uncertain: list[str] | None = None) -> dict:
    """項目ごとの信頼度（0〜100）と、その根拠を返す。

    - OCR の行に同じ値がある → その行の OCR の信頼度
    - OCR の行に見つからない → 50（生成 AI が読んだが、裏付けがない）
    - 生成 AI 自身が「自信がない」と言った項目 → 最大 60
    - OCR が使えなかった（lines が空） → 50
    """
    uncertain = set(uncertain or [])
    result: dict[str, float] = {}
    sources: dict[str, str] = {}

    def put(key: str, variants: list[str]):
        if fields.get(key) in (None, ""):
            return
        conf = best_line_confidence(variants, lines) if lines else None
        if conf is None:
            conf, src = 50.0, "not-found-in-ocr"
        else:
            src = "ocr-line"
        if key in uncertain:
            conf, src = min(conf, 60.0), src + "+model-uncertain"
        result[key] = round(conf, 1)
        sources[key] = src

    vendor = compact(fields.get("vendor"))
    # 店名は OCR で 1 行に収まらないこともあるので、先頭の 4 文字で探す
    put("vendor", [vendor[:4]] if vendor else [])
    put("date", date_variants(fields.get("date") or ""))
    for key in ("total", "tax"):
        v = fields.get(key)
        put(key, [str(v)] if isinstance(v, int) else [])  # 行の側もカンマを除いて比べる
    reg = fields.get("registration_number")
    put("registration_number", [compact(reg)] if reg else [])
    return {"values": result, "sources": sources}
