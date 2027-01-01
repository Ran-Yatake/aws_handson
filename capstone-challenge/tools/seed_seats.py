"""席データ（seats.json の公演と席）を用意する。どの設計でも、同じ公演と席を使います。

使い方:
  python seed_seats.py --csv my-seats                 CSV を 2 つ作る（RDS など、自分の設計で取り込む用。AWS には接続しない）
  python seed_seats.py --table capstone-challenge     DynamoDB に入れる（08 章の案 A のテーブルの形）
  python seed_seats.py --table capstone-challenge --reset-tests
                                                      TEST- で始まる公演の席を、空席に戻す

--table は「まだない項目だけ」を入れるので、何度実行しても、予約済みの席は消えません。
--reset-tests は、テスト用の公演の席だけを空席にします（テストが途中で止まったとき用）。
"""
import argparse
import csv
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).parent
EVENT_FIELDS = ["eventId", "title", "venue", "startsAt", "saleStartsAt", "price"]


def load() -> list[dict]:
    return json.loads((HERE / "seats.json").read_text(encoding="utf-8"))["events"]


def seat_ids(event: dict) -> list[str]:
    return [f"{row}-{n}" for row in event["rows"] for n in range(1, event["seatsPerRow"] + 1)]


def dynamodb_items(events: list[dict]):
    """案 A のテーブルの形にする（lambda/reservation_api/app.py の説明と同じ）"""
    for e in events:
        yield {"pk": "EVENTS", "sk": e["eventId"], **{k: e[k] for k in EVENT_FIELDS[1:]}}
        for seat in seat_ids(e):
            yield {"pk": f"EVENT#{e['eventId']}", "sk": f"SEAT#{seat}"}


def write_csv(prefix: str) -> None:
    events = load()
    with open(f"{prefix}-events.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(EVENT_FIELDS)
        w.writerows([e[k] for k in EVENT_FIELDS] for e in events)
    with open(f"{prefix}-seats.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["eventId", "seatId"])
        w.writerows([e["eventId"], s] for e in events for s in seat_ids(e))
    print(f"{prefix}-events.csv と {prefix}-seats.csv を作りました。")


def write_table(name: str, region: str, reset: bool) -> None:
    import boto3
    from botocore.exceptions import ClientError

    account = boto3.client("sts", region_name=region).get_caller_identity()["Account"]
    print(f"書き込み先: アカウント ****{account[-4:]} / {region} / テーブル {name}")
    if input("自分の学習用の環境で、間違いありませんか？ (yes と入力): ").strip() != "yes":
        sys.exit("中止しました。")
    table = boto3.resource("dynamodb", region_name=region).Table(name)
    events = load()
    if reset:
        count = 0
        for e in events:
            if e["eventId"].startswith("TEST-"):
                for seat in seat_ids(e):
                    table.put_item(Item={"pk": f"EVENT#{e['eventId']}", "sk": f"SEAT#{seat}"})
                    count += 1
        print(f"テスト用の {count} 席を、空席に戻しました。")
        return
    added = kept = 0
    for item in dynamodb_items(events):
        try:
            table.put_item(Item=item, ConditionExpression="attribute_not_exists(pk)")
            added += 1
        except ClientError as err:
            if err.response["Error"]["Code"] != "ConditionalCheckFailedException":
                raise
            kept += 1
    print(f"入れた項目 {added} 件、すでにあった項目 {kept} 件")


def main() -> None:
    p = argparse.ArgumentParser(description="公演と席のデータを用意する")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--csv", metavar="名前", help="CSV を作る（<名前>-events.csv と <名前>-seats.csv）")
    g.add_argument("--table", metavar="テーブル名", help="DynamoDB に入れる（案 A の形）")
    p.add_argument("--region", default="ap-northeast-1")
    p.add_argument("--reset-tests", action="store_true", help="テスト用の公演の席だけを空席に戻す（--table と一緒に使う）")
    a = p.parse_args()
    if a.csv:
        write_csv(a.csv)
    else:
        write_table(a.table, a.region, a.reset_tests)


if __name__ == "__main__":
    main()
