"""配信に Timed Metadata を「手で」埋め込む（05 章）。配信中でないと失敗します。

    python metadata.py send "このあと 21 時から質問コーナーです"   # 画面の下に流れるお知らせ
    python metadata.py burst --count 12                           # 1 秒に何回まで送れるかを試す（上限は 5 回）
    python metadata.py size "長い文……"                             # 1 KB の上限に収まるかを確かめる（送らない）
"""
import argparse
import json
import time

import boto3
from botocore.exceptions import ClientError

from stack_outputs import REGION, get

LIMIT_BYTES = 1024
ivs = boto3.client("ivs", region_name=REGION)


def payload(text: str) -> str:
    # 視聴ページ（web/js/viewer.js）は "t" の値で、何の知らせかを見分ける
    return json.dumps({"t": "msg", "text": text, "ts": int(time.time())}, ensure_ascii=False, separators=(",", ":"))


def put(metadata: str) -> None:
    ivs.put_metadata(channelArn=get("ChannelArn"), metadata=metadata)


def send(text: str) -> None:
    data = payload(text)
    try:
        put(data)
        print(f"送りました（{len(data.encode('utf-8'))} バイト）: {data}")
    except ClientError as e:
        code = e.response["Error"]["Code"]
        if code == "ChannelNotBroadcasting":
            raise SystemExit("配信していないので送れません。OBS か test_stream.py で配信を始めてから送ってください。")
        raise


def burst(count: int) -> None:
    ok = throttled = 0
    started = time.perf_counter()
    for i in range(count):
        try:
            put(payload(f"連打テスト {i + 1}/{count}"))
            ok += 1
            print(f"{i + 1:3d}: OK")
        except ClientError as e:
            code = e.response["Error"]["Code"]
            if code == "ChannelNotBroadcasting":
                raise SystemExit("配信していないので送れません。")
            throttled += 1
            print(f"{i + 1:3d}: {code}")
    elapsed = time.perf_counter() - started
    print(f"\n{elapsed:.2f} 秒で {count} 回: 成功 {ok} 回 / 断られた {throttled} 回")
    print("上限（1 チャンネルあたり 1 秒に 5 回）を超えると ThrottlingException になります。")


def size(text: str) -> None:
    data = payload(text)
    n = len(data.encode("utf-8"))
    print(f"{n} バイト（上限 {LIMIT_BYTES} バイト）: {'OK' if n <= LIMIT_BYTES else '大きすぎます'}")
    print("日本語は 1 文字 3 バイト（UTF-8）なので、300 文字ほどで上限に近づきます。")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Timed Metadata を手で送る")
    sub = parser.add_subparsers(dest="command", required=True)
    p_send = sub.add_parser("send", help="お知らせを 1 つ送る")
    p_send.add_argument("text")
    p_burst = sub.add_parser("burst", help="続けて送り、上限を確かめる")
    p_burst.add_argument("--count", type=int, default=12)
    p_size = sub.add_parser("size", help="大きさだけを確かめる（送らない）")
    p_size.add_argument("text")
    args = parser.parse_args()
    if args.command == "send":
        send(args.text)
    elif args.command == "burst":
        burst(min(args.count, 30))  # 学習用: 送りすぎないように 30 回まで
    else:
        size(args.text)
