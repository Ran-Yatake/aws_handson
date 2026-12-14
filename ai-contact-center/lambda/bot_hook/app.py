"""Lex V2 のコードフック：予約の確認・変更、営業時間の案内、オペレーターへの引き継ぎの準備。

Lex は、スロットを聞くたび（DialogCodeHook）と、最後（FulfillmentCodeHook）にこの関数を呼ぶ。
返す sessionAttributes は、Connect の問い合わせフローから $.Lex.SessionAttributes.〇〇 で読める。
"""
import datetime
import os

import boto3

TABLE_NAME = os.environ.get("TABLE_NAME", "ai-contact-center-reservations")
SHOP_NAME = os.environ.get("SHOP_NAME", "洋食屋 ほしまめ亭")
OPERATOR_HOURS = os.environ.get("OPERATOR_HOURS", "09:00から21:00まで")
MAX_PARTY_SIZE = int(os.environ.get("MAX_PARTY_SIZE", "8"))
MAX_TRIES = 2  # 予約番号を聞き直す回数の上限。超えたらオペレーターへ

# 店の営業時間（架空）。月曜は定休日
SHOP_HOURS_TEXT = "ランチは11時から14時半、ディナーは17時から21時まで、ラストオーダーは20時半です。定休日は毎週月曜日です。"
CLOSED_WEEKDAYS = {0}  # 0 = 月曜日
JST = datetime.timezone(datetime.timedelta(hours=9))

TOPICS = {
    "CheckReservation": "予約の確認",
    "ChangeReservation": "予約の変更",
    "BusinessHours": "営業時間",
    "TalkToAgent": "オペレーター希望",
    "FallbackIntent": "ボットが聞き取れなかった用件",
}
WEEKDAY_JA = "月火水木金土日"

_table = None


def table():
    """DynamoDB のテーブル（テストでは差し替えられるように関数にしている）"""
    global _table
    if _table is None:
        _table = boto3.resource("dynamodb").Table(TABLE_NAME)
    return _table


def today():
    return datetime.datetime.now(JST).date()


# ---------- Lex V2 の入出力を扱う小さな部品 ----------

def slot_value(intent, name):
    """スロットの値（解釈済みの値）を取り出す。まだ聞いていなければ None"""
    slot = (intent.get("slots") or {}).get(name)
    if not slot or not slot.get("value"):
        return None
    value = slot["value"]
    return value.get("interpretedValue") or value.get("originalValue")


def message(text):
    return [{"contentType": "PlainText", "content": text}]


def close(event, attrs, text, state="Fulfilled"):
    """インテントを終える（Lex は Connect に結果を返す）"""
    intent = event["sessionState"]["intent"]
    intent["state"] = state
    return {
        "sessionState": {"sessionAttributes": attrs, "dialogAction": {"type": "Close"}, "intent": intent},
        "messages": message(text),
    }


def elicit_slot(event, attrs, slot, text):
    """スロットを聞き直す（今の値は消す）"""
    intent = event["sessionState"]["intent"]
    intent["slots"][slot] = None
    return {
        "sessionState": {
            "sessionAttributes": attrs,
            "dialogAction": {"type": "ElicitSlot", "slotToElicit": slot},
            "intent": intent,
        },
        "messages": message(text),
    }


def delegate(event, attrs):
    """次に何を聞くかは Lex に任せる（未入力のスロット・確認プロンプト）"""
    return {
        "sessionState": {
            "sessionAttributes": attrs,
            "dialogAction": {"type": "Delegate"},
            "intent": event["sessionState"]["intent"],
        }
    }


def escalate(event, attrs, reason, text):
    """オペレーターに引き継ぐ印を付けて終える（フローが escalate を見て転送する）"""
    attrs["escalate"] = "true"
    attrs["reason"] = reason
    return close(event, attrs, text + " オペレーターにおつなぎします。", state="Fulfilled")


# ---------- 予約データ ----------

def get_reservation(number):
    if not number or not str(number).isdigit():
        return None
    item = table().get_item(Key={"pk": f"RES#{int(number)}"}).get("Item")
    if not item or item.get("status") == "CANCELLED":
        return None
    return item


def spoken_date(iso):
    d = datetime.date.fromisoformat(iso)
    return f"{d.month}月{d.day}日（{WEEKDAY_JA[d.weekday()]}）"


def describe(item):
    return (
        f"ご予約番号{item['reservationId']}、{item['customerName']}様、"
        f"{spoken_date(item['date'])}の{item['time']}から、{int(item['partySize'])}名様で承っております。"
    )


def check_number(event, attrs, intent):
    """予約番号があるかを確かめる。なければ聞き直し、何度もだめならオペレーターへ"""
    number = slot_value(intent, "ReservationNumber")
    if number is None:
        return None, None
    item = get_reservation(number)
    if item:
        attrs["reservationId"] = str(item["reservationId"])
        attrs["customerName"] = str(item["customerName"])
        attrs.pop("tries", None)
        return item, None
    tries = int(attrs.get("tries", "0")) + 1
    attrs["tries"] = str(tries)
    attrs["reservationId"] = str(number)
    if tries >= MAX_TRIES:
        return None, escalate(event, attrs, "予約番号が見つからない", f"予約番号{number}のご予約が見つかりませんでした。")
    return None, elicit_slot(
        event, attrs, "ReservationNumber", f"予約番号{number}のご予約が見つかりませんでした。もう一度、4 桁の予約番号をお願いします。"
    )


# ---------- インテントごとの処理 ----------

def check_reservation(event, attrs, intent, source):
    item, response = check_number(event, attrs, intent)
    if response:
        return response
    if source == "DialogCodeHook" or item is None:
        return delegate(event, attrs)
    return close(event, attrs, describe(item))


def validate_change(event, attrs, intent):
    """変更後の日付と人数を確かめる。問題があれば聞き直すか、オペレーターへ"""
    new_date = slot_value(intent, "NewDate")
    if new_date:
        try:
            d = datetime.date.fromisoformat(new_date)
        except ValueError:
            return elicit_slot(event, attrs, "NewDate", "日付が聞き取れませんでした。もう一度、日付をお願いします。")
        if d <= today():
            return elicit_slot(event, attrs, "NewDate", "変更は明日以降の日付でお願いします。何日にされますか？")
        if d > today() + datetime.timedelta(days=60):
            return elicit_slot(event, attrs, "NewDate", "ご予約は 60 日先までです。もう一度、日付をお願いします。")
        if d.weekday() in CLOSED_WEEKDAYS:
            return elicit_slot(event, attrs, "NewDate", f"{spoken_date(new_date)}は定休日です。別の日付をお願いします。")
    size = slot_value(intent, "PartySize")
    if size:
        if not str(size).isdigit() or int(size) < 1:
            return elicit_slot(event, attrs, "PartySize", "人数をもう一度お願いします。")
        if int(size) > MAX_PARTY_SIZE:
            return escalate(event, attrs, f"{size}名の団体予約", f"{MAX_PARTY_SIZE}名様を超えるご予約は、担当者が承ります。")
    return None


def change_reservation(event, attrs, intent, source):
    item, response = check_number(event, attrs, intent)
    if response:
        return response
    response = validate_change(event, attrs, intent)
    if response:
        return response
    if source == "DialogCodeHook" or item is None:
        return delegate(event, attrs)  # 足りないスロットと「よろしいですか？」は Lex が聞く

    if intent.get("confirmationState") == "Denied":
        return close(event, attrs, "かしこまりました。変更は取りやめます。")
    new_date = slot_value(intent, "NewDate")
    size = int(slot_value(intent, "PartySize"))
    now = datetime.datetime.now(JST).isoformat(timespec="seconds")
    try:
        # 条件付き更新：キャンセル済みの予約は変えない
        table().update_item(
            Key={"pk": item["pk"]},
            UpdateExpression="SET #d = :d, partySize = :p, updatedAt = :u, updatedBy = :b",
            ConditionExpression="attribute_exists(pk) AND #s = :ok",
            ExpressionAttributeNames={"#d": "date", "#s": "status"},
            ExpressionAttributeValues={":d": new_date, ":p": size, ":u": now, ":b": "bot", ":ok": "CONFIRMED"},
        )
    except Exception as e:  # ConditionalCheckFailedException など
        print(f"update failed: {e}")
        return escalate(event, attrs, "予約の更新に失敗", "申し訳ございません。ご予約を変更できませんでした。")
    item.update({"date": new_date, "partySize": size})
    return close(event, attrs, "変更しました。" + describe(item))


def business_hours(event, attrs, intent, source):
    d = today()
    today_text = "本日は定休日です。" if d.weekday() in CLOSED_WEEKDAYS else "本日は営業しております。"
    return close(event, attrs, f"{SHOP_NAME}の営業時間をご案内します。{SHOP_HOURS_TEXT}{today_text}")


def talk_to_agent(event, attrs, intent, source):
    attrs["reason"] = attrs.get("reason") or "お客様がオペレーターを希望"
    return close(event, attrs, "かしこまりました。")


def fallback(event, attrs, intent, source):
    attrs["reason"] = "ボットが用件を聞き取れなかった"
    attrs["lastUtterance"] = (event.get("inputTranscript") or "")[:200]
    return close(event, attrs, "うまく聞き取れませんでした。")


HANDLERS = {
    "CheckReservation": check_reservation,
    "ChangeReservation": change_reservation,
    "BusinessHours": business_hours,
    "TalkToAgent": talk_to_agent,
    "FallbackIntent": fallback,
}


def handler(event, context):
    intent = event["sessionState"]["intent"]
    name = intent["name"]
    source = event.get("invocationSource", "FulfillmentCodeHook")
    attrs = dict(event["sessionState"].get("sessionAttributes") or {})
    attrs.pop("escalate", None)  # 前のインテントの印を消す
    attrs["topic"] = TOPICS.get(name, name)
    # 会話の中身（個人情報）はログに出さない。インテント名と段階だけ
    print(f"intent={name} source={source} mode={event.get('inputMode')}")
    fn = HANDLERS.get(name)
    if fn is None:
        return close(event, attrs, "かしこまりました。")
    return fn(event, attrs, intent, source)
