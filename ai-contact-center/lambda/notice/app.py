"""問い合わせフローから呼ばれる Lambda：店からのお知らせを入れた、最初のあいさつを作る。

Connect は {"Details": {"ContactData": {...}, "Parameters": {...}}} を渡す。
返した値（文字列だけの平らな辞書）は、フローで $.External.〇〇 として使える。
"""
import os

import boto3

TABLE_NAME = os.environ.get("TABLE_NAME", "ai-contact-center-reservations")
SHOP_NAME = os.environ.get("SHOP_NAME", "洋食屋 ほしまめ亭")

_table = None


def table():
    global _table
    if _table is None:
        _table = boto3.resource("dynamodb").Table(TABLE_NAME)
    return _table


def handler(event, context):
    contact = (event.get("Details") or {}).get("ContactData") or {}
    channel = contact.get("Channel", "VOICE")
    print(f"contactId={contact.get('ContactId')} channel={channel}")

    notice = ""
    try:
        item = table().get_item(Key={"pk": "NOTICE"}).get("Item")
        if item and item.get("enabled", True):
            notice = str(item.get("text", ""))
    except Exception as e:  # お知らせが読めなくても、あいさつは続ける
        print(f"notice read failed: {e}")

    first = "お電話ありがとうございます。" if channel == "VOICE" else "お問い合わせありがとうございます。"
    greeting = f"{first}{SHOP_NAME}です。"
    if notice:
        greeting += f"お知らせです。{notice}"
    return {"greeting": greeting, "hasNotice": "true" if notice else "false", "channel": channel}
