"""03 章：架空の予約データと「店からのお知らせ」を DynamoDB に入れる。

    python seed_data.py                 # 予約を入れ直す（日付は今日をもとに決まる）
    python seed_data.py --list          # 予約の一覧を表示する
    python seed_data.py --notice "本日は貸切のため、ディナーは18時からです。"   # お知らせを設定
    python seed_data.py --clear-notice  # お知らせを消す
"""
import argparse
import datetime

from stack_outputs import outputs, session

JST = datetime.timezone(datetime.timedelta(hours=9))

# 架空の予約（名前もすべて架空）。days は「今日から何日後か」。月曜日（定休日）には自動でずらす
RESERVATIONS = [
    ("1001", "星野", 3, "18:00", 2, "CONFIRMED", "窓側の席を希望"),
    ("1002", "豆田", 5, "12:00", 4, "CONFIRMED", ""),
    ("1003", "月岡", 7, "19:30", 3, "CONFIRMED", "誕生日のケーキ"),
    ("1004", "空野", 1, "11:30", 1, "CONFIRMED", ""),
    ("1005", "小石川", 10, "17:30", 6, "CONFIRMED", "子ども用の椅子 1 つ"),
    ("1006", "畑中", 4, "13:00", 2, "CANCELLED", "キャンセル済み（ボットからは見つからない）"),
    ("1007", "雲井", 14, "18:30", 8, "CONFIRMED", "コース料理"),
    ("1008", "森下", 2, "20:00", 2, "CONFIRMED", ""),
]


def business_day(days):
    d = datetime.datetime.now(JST).date() + datetime.timedelta(days=days)
    while d.weekday() == 0:  # 月曜日は定休日
        d += datetime.timedelta(days=1)
    return d.isoformat()


def main():
    p = argparse.ArgumentParser(description="架空の予約データを入れる")
    p.add_argument("--list", action="store_true", help="予約の一覧を表示する")
    p.add_argument("--notice", help="店からのお知らせ（最初のあいさつで読み上げる）")
    p.add_argument("--clear-notice", action="store_true", help="お知らせを消す")
    args = p.parse_args()

    table = session().resource("dynamodb").Table(outputs()["TableName"])
    now = datetime.datetime.now(JST).isoformat(timespec="seconds")

    if args.notice is not None:
        table.put_item(Item={"pk": "NOTICE", "text": args.notice, "enabled": True, "updatedAt": now})
        print(f"お知らせを設定しました：{args.notice}")
        return
    if args.clear_notice:
        table.delete_item(Key={"pk": "NOTICE"})
        print("お知らせを消しました。")
        return
    if not args.list:
        with table.batch_writer() as batch:
            for rid, name, days, time, size, status, memo in RESERVATIONS:
                batch.put_item(Item={
                    "pk": f"RES#{rid}", "reservationId": rid, "customerName": name, "date": business_day(days),
                    "time": time, "partySize": size, "status": status, "memo": memo, "updatedAt": now, "updatedBy": "seed",
                })
        print(f"{len(RESERVATIONS)} 件の架空の予約を入れました（テーブル {table.name}）。\n")

    items = [i for i in table.scan()["Items"] if i["pk"].startswith("RES#")]
    print(f"{'番号':6}{'名前':8}{'日付':12}{'時刻':7}{'人数':5}{'状態':11}{'更新者':8}メモ")
    for i in sorted(items, key=lambda x: x["reservationId"]):
        print(f"{i['reservationId']:8}{i['customerName']:7}{i['date']:13}{i['time']:8}{int(i['partySize']):<6}"
              f"{i['status']:12}{i.get('updatedBy', ''):9}{i.get('memo', '')}")
    notice = table.get_item(Key={"pk": "NOTICE"}).get("Item")
    print(f"\nお知らせ：{notice['text'] if notice else '（なし）'}")


if __name__ == "__main__":
    main()
