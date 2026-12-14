"""規程のルール（lambda/common/python/expense_rules.py）を、AWS を使わずに手元で試す（05 章）。

    python try_rules.py                 # 用意した例を全部チェックする
    python try_rules.py --deadline 2026-12-08   # その日に使った費用の申請期限を表示する

Lambda と同じファイルを読み込むので、ルールを書き換えたら、ここで試してからデプロイできます。
"""
import argparse
import sys
from datetime import date
from pathlib import Path

sys.dont_write_bytecode = True  # __pycache__ を作らない
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "lambda" / "common" / "python"))
import expense_rules as rules  # noqa: E402

SUBMITTED = date(2026, 12, 8)  # 申請した日（例をいつ実行しても同じ結果になるように固定）

BASE = {"doc_type": "receipt", "vendor": "文具のこまち 星見台駅前店", "date": "2026-12-04", "total": 1980, "tax": 180,
        "registration_number": "T0123456789012",
        "items": [{"name": "ノート", "quantity": 3, "unit_price": 220, "amount": 660},
                  {"name": "ペン", "quantity": 2, "unit_price": 660, "amount": 1320}]}


def case(name, fields=None, claim=None, conf=None, expect=None):
    f = dict(BASE, **(fields or {}))
    c = dict({"category": "supplies", "purpose": "文房具の補充"}, **(claim or {}))
    return name, f, c, conf, expect


CASES = [
    case("問題なし", expect="AUTO_APPROVE"),
    case("合計が読めない", {"total": None}, expect="REVIEW"),
    case("日付の信頼度が低い", conf={"vendor": 99, "date": 62, "total": 98}, expect="REVIEW"),
    case("明細の合計と合わない", {"total": 1890}, expect="REVIEW"),
    case("期限を過ぎた（10 月 15 日に使った）", {"date": "2026-10-15"}, expect="REVIEW"),
    case("3 か月を過ぎた（8 月 1 日に使った）", {"date": "2026-08-01"}, expect="AUTO_RETURN"),
    case("物品 1 万円以上・事前承認なし", {"total": 12100, "items": []}, expect="REVIEW"),
    case("物品 1 万円以上・事前承認あり", {"total": 12100, "items": []}, {"preApproved": True}, expect="AUTO_APPROVE"),
    case("物品 5 万円以上（備品申請）", {"total": 54780, "items": []}, {"preApproved": True}, expect="REVIEW"),
    case("交際費 4 人で 24,400 円", {"total": 24400, "items": []},
         {"category": "entertainment", "attendees": 4, "preApproved": True}, expect="REVIEW"),
    case("交際費 4 人で 24,400 円・部長が主催", {"total": 24400, "items": []},
         {"category": "entertainment", "attendees": 4, "preApproved": True, "hostIsManager": True}, expect="AUTO_APPROVE"),
    case("タクシー・理由なし", {"vendor": "つばめ交通株式会社", "items": [{"name": "タクシー運賃", "amount": 3240}], "total": 3240},
         {"category": "transport", "purpose": "お客さま先への移動"}, expect="REVIEW"),
    case("タクシー・機材の運搬", {"vendor": "つばめ交通株式会社", "items": [{"name": "タクシー運賃", "amount": 3240}], "total": 3240},
         {"category": "transport", "purpose": "展示会の機材を運ぶため"}, expect="AUTO_APPROVE"),
    case("3 万円以上で領収書以外", {"doc_type": "other", "total": 33000, "items": []},
         {"category": "communication"}, expect="REVIEW"),
]


def main():
    parser = argparse.ArgumentParser(description="規程のルールを手元で試す")
    parser.add_argument("--deadline", help="この日（YYYY-MM-DD）に使った費用の申請期限を表示する")
    args = parser.parse_args()
    if args.deadline:
        used = rules.parse_date(args.deadline)
        if not used:
            sys.exit("日付は YYYY-MM-DD で指定してください")
        print(f"{used} に使った費用 → 申請期限は {rules.deadline_for(used)}（翌月の第 {rules.POLICY['deadline_business_day']} 営業日）")
        print(f"                       → {rules.add_months(used, rules.POLICY['max_age_months'])} を過ぎると原則精算できません")
        return

    print(f"申請日: {SUBMITTED}\n")
    ok = 0
    for name, fields, claim, conf, expect in CASES:
        issues = rules.check(rules.normalize_fields(fields), claim, conf, SUBMITTED)
        decision = rules.decide(issues)
        mark = "OK " if decision == expect else "NG "
        ok += decision == expect
        print(f"{mark} {name:32} → {decision:12}（期待: {expect}）")
        for i in issues:
            print(f"      [{i['severity']:6}] {i['code']:20} {i['message']}")
    print(f"\n{ok} / {len(CASES)} 件が期待どおりでした。")


if __name__ == "__main__":
    main()
