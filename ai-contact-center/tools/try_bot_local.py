"""05 章：Lex のコードフック（lambda/bot_hook/app.py）を、AWS を使わずに手元で試す。

Lex が Lambda に渡すイベントを手で作り、DynamoDB の代わりにメモリ上の表を使います。
    python try_bot_local.py            # 用意したシナリオをすべて流す
    python try_bot_local.py --only 3   # シナリオ 3 だけ
"""
import argparse
import copy
import datetime
import importlib.util
import os
import sys
import types

sys.dont_write_bytecode = True  # __pycache__ を作らない
try:
    import boto3  # noqa: F401  venv に入っていれば本物を使う（この試験では呼ばない）
except ImportError:
    sys.modules["boto3"] = types.ModuleType("boto3")  # boto3 がなくても動くように、空の部品で代用

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.join(HERE, "..", "lambda", "bot_hook", "app.py")
spec = importlib.util.spec_from_file_location("bot_hook_app", APP)
app = importlib.util.module_from_spec(spec)
spec.loader.exec_module(app)


class FakeTable:
    """DynamoDB の Table の代わり（get_item と update_item だけ）"""

    def __init__(self, items):
        self.items = {i["pk"]: dict(i) for i in items}

    def get_item(self, Key):
        item = self.items.get(Key["pk"])
        return {"Item": dict(item)} if item else {}

    def update_item(self, Key, UpdateExpression, ConditionExpression, ExpressionAttributeNames, ExpressionAttributeValues):
        item = self.items.get(Key["pk"])
        if not item or item.get("status") != ExpressionAttributeValues[":ok"]:
            raise RuntimeError("ConditionalCheckFailedException")
        item.update({"date": ExpressionAttributeValues[":d"], "partySize": ExpressionAttributeValues[":p"],
                     "updatedBy": ExpressionAttributeValues[":b"]})


def next_weekday(weekday, after_days=2):
    """今日から after_days 日以降で、最初の指定の曜日（0=月）"""
    d = app.today() + datetime.timedelta(days=after_days)
    while d.weekday() != weekday:
        d += datetime.timedelta(days=1)
    return d.isoformat()


def slot(value):
    return {"value": {"originalValue": str(value), "interpretedValue": str(value), "resolvedValues": [str(value)]}} if value else None


def event(intent, slots=None, source="DialogCodeHook", confirmation="None", attrs=None, transcript=""):
    """Lex V2 が Lambda に渡すイベント（必要なところだけ）"""
    return {
        "invocationSource": source,
        "inputMode": "Text",
        "inputTranscript": transcript,
        "sessionState": {
            "sessionAttributes": dict(attrs or {}),
            "intent": {"name": intent, "slots": {k: slot(v) for k, v in (slots or {}).items()},
                       "state": "InProgress", "confirmationState": confirmation},
        },
    }


def run(title, steps):
    print(f"\n=== {title}")
    attrs = {"channel": "LOCAL"}
    for ev in steps:
        ev = copy.deepcopy(ev)
        ev["sessionState"]["sessionAttributes"].update(attrs)
        res = app.handler(ev, None)
        st = res["sessionState"]
        attrs = st.get("sessionAttributes", {})
        action = st["dialogAction"]
        msg = " ".join(m["content"] for m in res.get("messages", []))
        slots = {k: (v or {}).get("value", {}).get("interpretedValue") for k, v in st["intent"]["slots"].items()} if st["intent"].get("slots") else {}
        print(f"- {ev['invocationSource']:19} → {action['type']}{'(' + action['slotToElicit'] + ')' if action.get('slotToElicit') else ''}"
              f" {('「' + msg + '」') if msg else ''}")
        print(f"    スロット={slots} 属性={ {k: v for k, v in attrs.items() if k != 'channel'} }")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--only", type=int)
    args = p.parse_args()

    soon = (app.today() + datetime.timedelta(days=3)).isoformat()
    app._table = FakeTable([
        {"pk": "RES#1001", "reservationId": "1001", "customerName": "星野", "date": soon, "time": "18:00", "partySize": 2, "status": "CONFIRMED"},
        {"pk": "RES#1002", "reservationId": "1002", "customerName": "豆田", "date": soon, "time": "12:00", "partySize": 4, "status": "CONFIRMED"},
        {"pk": "RES#1006", "reservationId": "1006", "customerName": "畑中", "date": soon, "time": "13:00", "partySize": 2, "status": "CANCELLED"},
    ])
    friday, monday = next_weekday(4), next_weekday(0)
    yesterday = (app.today() - datetime.timedelta(days=1)).isoformat()

    scenarios = [
        ("1. 予約の確認（1001 がある）", [
            event("CheckReservation", {"ReservationNumber": "1001"}),
            event("CheckReservation", {"ReservationNumber": "1001"}, source="FulfillmentCodeHook"),
        ]),
        ("2. 予約の確認（番号が 2 回とも見つからない → オペレーターへ）", [
            event("CheckReservation", {"ReservationNumber": "9999"}),
            event("CheckReservation", {"ReservationNumber": "1006"}),
        ]),
        ("3. 予約の変更（定休日・過去の日付は聞き直す → 金曜日・3 名で確定）", [
            event("ChangeReservation", {"ReservationNumber": "1002", "NewDate": monday}),
            event("ChangeReservation", {"ReservationNumber": "1002", "NewDate": yesterday}),
            event("ChangeReservation", {"ReservationNumber": "1002", "NewDate": friday}),
            event("ChangeReservation", {"ReservationNumber": "1002", "NewDate": friday, "PartySize": "3"}),
            event("ChangeReservation", {"ReservationNumber": "1002", "NewDate": friday, "PartySize": "3"},
                  source="FulfillmentCodeHook", confirmation="Confirmed"),
        ]),
        ("4. 予約の変更（12 名 → 団体はオペレーターへ）", [
            event("ChangeReservation", {"ReservationNumber": "1001", "NewDate": friday, "PartySize": "12"}),
        ]),
        ("5. 予約の変更（確認で「いいえ」）", [
            event("ChangeReservation", {"ReservationNumber": "1001", "NewDate": friday, "PartySize": "2"},
                  source="FulfillmentCodeHook", confirmation="Denied"),
        ]),
        ("6. 営業時間", [event("BusinessHours", source="FulfillmentCodeHook")]),
        ("7. オペレーター希望", [event("TalkToAgent", source="FulfillmentCodeHook")]),
        ("8. 聞き取れない（FallbackIntent）", [event("FallbackIntent", source="FulfillmentCodeHook", transcript="あのー、駐車場って")]),
    ]
    for i, (title, steps) in enumerate(scenarios, 1):
        if args.only in (None, i):
            run(title, steps)
    print("\n変更後の 1002：", app._table.items["RES#1002"])


if __name__ == "__main__":
    main()
