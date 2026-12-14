"""07 章：問い合わせレコード（CTR）を S3（Firehose が ctr/ に書く）から読んで一覧にする。

    python show_contacts.py              # 新しい順に 10 件
    python show_contacts.py --id <問い合わせ ID>   # 1 件の中身（JSON）を全部表示
"""
import argparse
import json

from stack_outputs import outputs, session


def iter_records(text):
    """Firehose は JSON を区切りなしでつなげて書くので、1 つずつ取り出す"""
    decoder = json.JSONDecoder()
    i = 0
    while i < len(text):
        while i < len(text) and text[i].isspace():
            i += 1
        if i >= len(text):
            break
        obj, i = decoder.raw_decode(text, i)
        yield obj


def load(bucket):
    s3 = session().client("s3")
    records = []
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix="ctr/"):
        for obj in page.get("Contents", []):
            body = s3.get_object(Bucket=bucket, Key=obj["Key"])["Body"].read().decode("utf-8")
            records.extend(iter_records(body))
    return records


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--id", help="問い合わせ ID（ContactId）")
    p.add_argument("--last", type=int, default=10)
    args = p.parse_args()

    records = load(outputs()["DataBucketName"])
    if not records:
        print("まだ CTR がありません。問い合わせが終わってから 1〜2 分待って、もう一度実行してください。")
        return
    if args.id:
        for r in records:
            if r.get("ContactId") == args.id:
                print(json.dumps(r, ensure_ascii=False, indent=2))
        return

    records.sort(key=lambda r: r.get("InitiationTimestamp") or "", reverse=True)
    print(f"{'開始（UTC）':21}{'チャネル':8}{'方法':10}{'キュー':16}{'オペレーター':12}{'用件':14}{'予約':6}問い合わせ ID")
    for r in records[: args.last]:
        attrs = r.get("Attributes") or {}
        queue = (r.get("Queue") or {}).get("Name") or "-"
        agent = (r.get("Agent") or {}).get("Username") or "-"
        print(f"{(r.get('InitiationTimestamp') or '')[:19]:21}{r.get('Channel', ''):10}{r.get('InitiationMethod', ''):12}"
              f"{queue[:12]:14}{agent:14}{attrs.get('topic', '-')[:10]:12}{attrs.get('reservationId', '-'):6}{r.get('ContactId')}")
    print(f"\n全部で {len(records)} 件。--id <問い合わせ ID> で 1 件の中身を表示します。")


if __name__ == "__main__":
    main()
