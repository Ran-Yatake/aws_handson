"""ストリームキー（配信用のパスワード）を扱う（04 章）。

    python stream_key.py show            # サーバーの URL と、伏せ字にしたストリームキーを表示する
    python stream_key.py show --reveal   # ストリームキーをすべて表示する（OBS に貼るときだけ。画面共有に注意）
    python stream_key.py stop            # いま流れている配信を止める（キーが漏れたときの最初の一手）
    python stream_key.py rotate          # キーを作り直す（古いキーは使えなくなる）

ストリームキーを知っている人は、だれでもこのチャンネルに配信できます。
CDK の出力・web/config.json・チャット・スクリーンショットに載せないでください。
"""
import argparse

import boto3
from botocore.exceptions import ClientError

from stack_outputs import REGION, get

ivs = boto3.client("ivs", region_name=REGION)


def current_key() -> dict:
    """チャンネルのストリームキーを探す（1 チャンネルに 1 つまで）。

    rotate で作り直すと、CDK の出力の StreamKeyArn とは違う ARN になるので、出力ではなく一覧から探す。"""
    channel_arn = get("ChannelArn")
    keys = ivs.list_stream_keys(channelArn=channel_arn).get("streamKeys", [])
    if not keys:
        raise SystemExit("ストリームキーがありません。python stream_key.py rotate で作ってください。")
    return ivs.get_stream_key(arn=keys[0]["arn"])["streamKey"]


def mask(value: str) -> str:
    return value[:10] + "*" * max(len(value) - 14, 4) + value[-4:]


def show(reveal: bool) -> None:
    key = current_key()
    print(f"サーバー（OBS の「サーバー」に入れる）: {get('IngestServer')}")
    print(f"ストリームキー                     : {key['value'] if reveal else mask(key['value'])}")
    print(f"キーの ARN                         : {key['arn']}")
    if not reveal:
        print("\n全部を表示するには --reveal を付けます（まわりに画面を見られていないか確認してから）。")


def stop() -> None:
    try:
        ivs.stop_stream(channelArn=get("ChannelArn"))
        print("配信を止めました（OBS などが自動で再接続することがあります。キーが漏れたなら rotate も実行）。")
    except ClientError as e:
        if e.response["Error"]["Code"] == "ChannelNotBroadcasting":
            print("いまは配信していません。")
        else:
            raise


def rotate() -> None:
    channel_arn = get("ChannelArn")
    for k in ivs.list_stream_keys(channelArn=channel_arn).get("streamKeys", []):
        ivs.delete_stream_key(arn=k["arn"])  # 古いキーを消す（1 チャンネルに 1 つまでなので、先に消す）
        print(f"古いキーを削除しました: {k['arn']}")
    new = ivs.create_stream_key(channelArn=channel_arn)["streamKey"]
    print(f"新しいキーを作りました: {new['arn']}")
    print(f"ストリームキー: {mask(new['value'])}（全部は show --reveal で）")
    print("OBS・ffmpeg の設定を、新しいキーに変えてください。")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="ストリームキーを扱う")
    sub = parser.add_subparsers(dest="command", required=True)
    p_show = sub.add_parser("show", help="サーバーとストリームキーを表示する")
    p_show.add_argument("--reveal", action="store_true", help="キーをすべて表示する")
    sub.add_parser("stop", help="いまの配信を止める")
    sub.add_parser("rotate", help="キーを作り直す")
    args = parser.parse_args()
    if args.command == "show":
        show(args.reveal)
    elif args.command == "stop":
        stop()
    else:
        rotate()
