"""経費精算の規程チェック（ルール）。

もとにしている規程: 株式会社ほしまめ工房（架空の会社）「経費精算手順書（M-01）第 3.0 版」
  ../../../../manual-qa-assistant/manuals/01-expense-reimbursement.md

ここには AWS を使わない「純粋な関数」だけを置く。
  - validate の Lambda（ワークフローの中で書類を検証する）
  - api の Lambda（確認者が修正した値をもう一度チェックする）
  - tools/try_rules.py（手元の PC でルールだけを試す。05 章）
の 3 か所から、同じコードを使う（Lambda にはレイヤーとして配る）。
"""
from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime, timedelta, timezone

JST = timezone(timedelta(hours=9))

# ------------------------------------------------------------
# 規程の数字（M-01 の節の番号をコメントに書いておく）
# ------------------------------------------------------------
POLICY = {
    "deadline_business_day": 5,          # 3. 使った月の翌月の第 5 営業日まで
    "max_age_months": 3,                 # 3. 使った日から 3 か月を過ぎた費用は原則精算できない
    "pre_approval_amount": 10_000,       # 4.2 物品 1 件 1 万円以上は購入前に部門長の承認
    "equipment_amount": 50_000,          # 4.2 1 件 5 万円以上の備品は経費精算ではなく備品申請（M-04）
    "entertainment_per_person": 5_000,   # 4.3 交際費は参加者 1 人あたり 5,000 円（税込）まで
    "entertainment_per_person_manager": 8_000,  # 4.3 部長以上が主催する場合は 8,000 円まで
    "receipt_required_amount": 30_000,   # 4.4 1 件 3 万円以上は領収書が必須
    "min_confidence": 85,                # 読み取りの信頼度がこれ未満の重要な項目は、人が確認する
}

# 費用の種類（M-01 の 2. 対象となる費用）
CATEGORIES = {
    "transport": "外出の交通費",
    "supplies": "消耗品費",
    "books": "書籍・資料代",
    "entertainment": "交際費",
    "communication": "通信費",
}

DOC_TYPES = {"receipt": "領収書", "invoice": "請求書", "claim_form": "経費精算書", "other": "その他"}

# 重要な項目（これが読めないと精算できない）
KEY_FIELDS = ["vendor", "date", "total"]

# タクシーを使ってよい理由（4.1）。目的の欄に、どれかの言葉が書かれているかを見る（簡易的な判定）
TAXI_WORDS = ("タクシー", "ハイヤー")
TAXI_REASON_WORDS = ("22時", "22 時", "深夜", "終電", "荷物", "機材", "体調", "やむを得ない")

# 祝日（学習用の簡易版: 2026〜2027 年の国民の祝日と振替休日）。
# 正確な祝日は内閣府の「国民の祝日について」で確認し、本番では会社の休日カレンダーを使う
HOLIDAYS = {
    # 2026 年
    "2026-01-01", "2026-01-12", "2026-02-11", "2026-02-23", "2026-03-20", "2026-04-29",
    "2026-05-03", "2026-05-04", "2026-05-05", "2026-05-06", "2026-07-20", "2026-08-11",
    "2026-09-21", "2026-09-22", "2026-09-23", "2026-10-12", "2026-11-03", "2026-11-23",
    # 2027 年
    "2027-01-01", "2027-01-11", "2027-02-11", "2027-02-23", "2027-03-21", "2027-03-22",
    "2027-04-29", "2027-05-03", "2027-05-04", "2027-05-05", "2027-07-19", "2027-08-11",
    "2027-09-20", "2027-09-23", "2027-10-11", "2027-11-03", "2027-11-23",
}

# 重大度: INFO = 表示だけ / REVIEW = 人が確認する / RETURN = 自動で差し戻す
SEVERITY_ORDER = {"INFO": 0, "REVIEW": 1, "RETURN": 2}


def issue(code: str, severity: str, message: str, field: str | None = None) -> dict:
    return {"code": code, "severity": severity, "message": message, "field": field}


# ------------------------------------------------------------
# 値をそろえる（正規化）
# ------------------------------------------------------------
def nfkc(text) -> str:
    """全角の数字・英字を半角にそろえる（「１２，３４０円」→「12,340円」）。"""
    return unicodedata.normalize("NFKC", str(text or "")).strip()


def parse_amount(value) -> int | None:
    """「¥12,340」「12340円」「12,340-」などを、整数の円にする。読めなければ None。"""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return int(round(value))
    text = nfkc(value).replace(",", "").replace("¥", "").replace("\\", "").replace("円", "")
    text = text.replace(" ", "").rstrip("-").rstrip("ー")
    if re.fullmatch(r"-?\d+", text):
        return int(text)
    return None


_DATE_PATTERNS = [
    (re.compile(r"(\d{4})[-/.年](\d{1,2})[-/.月](\d{1,2})日?"), 0),
    (re.compile(r"令和\s*(\d{1,2})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日"), 2018),  # 令和 1 年 = 2019 年
    (re.compile(r"R\s*(\d{1,2})[./](\d{1,2})[./](\d{1,2})"), 2018),
]


def parse_date(value) -> date | None:
    """「2026-04-18」「2026/4/18」「2026年4月18日」「令和8年4月18日」などを date にする。"""
    if isinstance(value, date):
        return value
    text = nfkc(value)
    if not text:
        return None
    for pattern, offset in _DATE_PATTERNS:
        m = pattern.search(text)
        if m:
            y, mo, d = (int(g) for g in m.groups())
            try:
                return date(y + offset, mo, d)
            except ValueError:
                return None
    return None


def normalize_fields(raw: dict | None) -> dict:
    """読み取った結果（Bedrock / Textract / 確認者の修正）を、同じ形にそろえる。"""
    raw = raw or {}
    items = []
    for it in raw.get("items") or []:
        if not isinstance(it, dict):
            continue
        amount = parse_amount(it.get("amount"))
        name = nfkc(it.get("name"))[:60]
        if not name and amount is None:
            continue
        items.append({
            "name": name,
            "quantity": parse_amount(it.get("quantity")),
            "unit_price": parse_amount(it.get("unit_price")),
            "amount": amount,
        })
    d = parse_date(raw.get("date") or raw.get("issue_date"))
    doc_type = str(raw.get("doc_type") or "other")
    reg = nfkc(raw.get("registration_number")).replace("-", "").replace(" ", "") or None
    return {
        "doc_type": doc_type if doc_type in DOC_TYPES else "other",
        "vendor": nfkc(raw.get("vendor"))[:80] or None,
        "date": d.isoformat() if d else None,
        "total": parse_amount(raw.get("total")),
        "tax": parse_amount(raw.get("tax")),
        "registration_number": reg,
        "items": items[:30],
    }


# ------------------------------------------------------------
# 日付の計算（営業日・期限）
# ------------------------------------------------------------
def is_business_day(d: date) -> bool:
    return d.weekday() < 5 and d.isoformat() not in HOLIDAYS


def nth_business_day(year: int, month: int, n: int) -> date:
    d = date(year, month, 1)
    count = 0
    while True:
        if is_business_day(d):
            count += 1
            if count == n:
                return d
        d += timedelta(days=1)


def add_months(d: date, months: int) -> date:
    y, m = divmod(d.month - 1 + months, 12)
    year, month = d.year + y, m + 1
    # 月末の調整（1 月 31 日 + 1 か月 → 2 月 28 日）
    for day in (d.day, 30, 29, 28):
        try:
            return date(year, month, day)
        except ValueError:
            continue
    raise ValueError("invalid date")


def deadline_for(used: date) -> date:
    """使った日の「翌月の第 5 営業日」（M-01 3. 申請の期限）。"""
    nxt = add_months(date(used.year, used.month, 1), 1)
    return nth_business_day(nxt.year, nxt.month, POLICY["deadline_business_day"])


def today_jst() -> date:
    return datetime.now(JST).date()


# ------------------------------------------------------------
# ルールのチェック
# ------------------------------------------------------------
def check(fields: dict, claim: dict, confidences: dict | None = None, submitted: date | None = None) -> list[dict]:
    """書類から読み取った値（fields）と、申請の内容（claim）を、規程に照らしてチェックする。

    fields:      normalize_fields() の結果
    claim:       {"category", "purpose", "attendees", "preApproved", "hostIsManager"}
    confidences: {"vendor": 98.5, "date": 62.0, ...}（読み取りの信頼度 0〜100。なければ調べない）
    submitted:   申請した日（期限の判定に使う。省略すると今日）
    """
    issues: list[dict] = []
    submitted = submitted or today_jst()
    category = claim.get("category") or ""
    purpose = nfkc(claim.get("purpose"))
    total = fields.get("total")

    # R1 必須の項目（店名・日付・合計）
    labels = {"vendor": "発行者（店名・会社名）", "date": "日付", "total": "合計金額"}
    for key in KEY_FIELDS:
        if fields.get(key) in (None, ""):
            issues.append(issue("MISSING_FIELD", "REVIEW", f"{labels[key]}が読み取れませんでした", key))

    # R2 読み取りの信頼度（低い項目は人が確認する）
    if confidences:
        for key in KEY_FIELDS:
            conf = confidences.get(key)
            if fields.get(key) not in (None, "") and conf is not None and conf < POLICY["min_confidence"]:
                issues.append(issue("LOW_CONFIDENCE", "REVIEW",
                                    f"{labels[key]}の読み取りの信頼度が低い（{conf:.0f}）", key))

    # R3 日付と期限（M-01 3.）
    used = parse_date(fields.get("date"))
    if used:
        if used > submitted:
            issues.append(issue("DATE_IN_FUTURE", "REVIEW", f"日付 {used} が申請日より後です", "date"))
        elif submitted > add_months(used, POLICY["max_age_months"]):
            issues.append(issue("EXPIRED", "RETURN",
                                f"使った日（{used}）から {POLICY['max_age_months']} か月を過ぎています（原則として精算できません）", "date"))
        else:
            limit = deadline_for(used)
            if submitted > limit:
                issues.append(issue("LATE", "REVIEW",
                                    f"申請の期限（{limit}・翌月の第 {POLICY['deadline_business_day']} 営業日）を過ぎています。"
                                    "遅延理由書と部門長の承認が必要です", "date"))

    # R4 合計の再計算（明細の合計 = 合計、または 明細の合計 + 消費税 = 合計）
    amounts = [it.get("amount") for it in fields.get("items") or [] if it.get("amount") is not None]
    if amounts and total is not None:
        s = sum(amounts)
        tax = fields.get("tax") or 0
        if s != total and s + tax != total:
            issues.append(issue("TOTAL_MISMATCH", "REVIEW",
                                f"明細の合計（{s:,} 円{f' + 税 {tax:,} 円' if tax else ''}）と合計金額（{total:,} 円）が合いません", "total"))
    for i, it in enumerate(fields.get("items") or []):
        q, u, a = it.get("quantity"), it.get("unit_price"), it.get("amount")
        if q and u and a is not None and q * u != a:
            issues.append(issue("ITEM_MISMATCH", "REVIEW",
                                f"明細 {i + 1}（{it.get('name')}）: {u:,} × {q} ≠ {a:,}", "items"))

    # R5 費用の種類ごとのルール（M-01 4.）
    if category not in CATEGORIES:
        issues.append(issue("UNKNOWN_CATEGORY", "REVIEW", "費用の種類が選ばれていません", "category"))
    if total is not None:
        if category == "supplies":
            if total >= POLICY["equipment_amount"]:
                issues.append(issue("EQUIPMENT", "REVIEW",
                                    f"{POLICY['equipment_amount']:,} 円以上の物品は、経費精算ではなく備品申請（M-04）の対象です", "total"))
            elif total >= POLICY["pre_approval_amount"] and not claim.get("preApproved"):
                issues.append(issue("NEED_PRE_APPROVAL", "REVIEW",
                                    f"{POLICY['pre_approval_amount']:,} 円以上の物品は、購入前に部門長の承認が必要です", "total"))
        if category == "entertainment":
            if not claim.get("preApproved"):
                issues.append(issue("NEED_PRE_APPROVAL", "REVIEW", "交際費は事前申請と上長の承認が必要です", "category"))
            people = int(claim.get("attendees") or 0)
            if people <= 0:
                issues.append(issue("NO_ATTENDEES", "REVIEW", "交際費の参加人数が入力されていません", "attendees"))
            else:
                limit = POLICY["entertainment_per_person_manager" if claim.get("hostIsManager") else "entertainment_per_person"]
                per = total // people
                if per > limit:
                    issues.append(issue("OVER_LIMIT", "REVIEW",
                                        f"1 人あたり {per:,} 円で、上限（{limit:,} 円）を超えています", "total"))
        if total >= POLICY["receipt_required_amount"] and fields.get("doc_type") not in ("receipt", "invoice"):
            issues.append(issue("RECEIPT_REQUIRED", "REVIEW",
                                f"{POLICY['receipt_required_amount']:,} 円以上は領収書（または請求書）が必要です", "doc_type"))

    # R6 タクシー（M-01 4.1）: 使ってよい理由が目的の欄に書かれているか
    if category == "transport":
        text = " ".join([fields.get("vendor") or ""] + [it.get("name") or "" for it in fields.get("items") or []])
        if any(w in text for w in TAXI_WORDS) and not any(w in purpose for w in TAXI_REASON_WORDS):
            issues.append(issue("TAXI_REASON", "REVIEW",
                                "タクシーの利用理由（22 時以降の帰宅・重い荷物・体調不良など）が目的の欄にありません", "purpose"))

    # R7 適格請求書の登録番号（T + 13 桁）。この教材では「表示だけ」にする
    reg = fields.get("registration_number")
    if reg and not re.fullmatch(r"T\d{13}", reg):
        issues.append(issue("REG_NUMBER_FORMAT", "INFO", f"登録番号 {reg} の形式が T + 13 桁ではありません", "registration_number"))
    if not reg and fields.get("doc_type") in ("receipt", "invoice"):
        issues.append(issue("REG_NUMBER_MISSING", "INFO", "登録番号（T + 13 桁）が見つかりません", "registration_number"))

    return issues


def decide(issues: list[dict]) -> str:
    """いちばん重い問題で、行き先を決める。"""
    worst = max((SEVERITY_ORDER.get(i["severity"], 0) for i in issues), default=0)
    if worst >= SEVERITY_ORDER["RETURN"]:
        return "AUTO_RETURN"
    if worst >= SEVERITY_ORDER["REVIEW"]:
        return "REVIEW"
    return "AUTO_APPROVE"


def reasons_text(issues: list[dict]) -> str:
    """メールに入れる「理由」の文章（INFO は入れない）。"""
    lines = [f"- [{i['severity']}] {i['message']}" for i in issues if i["severity"] != "INFO"]
    return "\n".join(lines) if lines else "- （なし）"
