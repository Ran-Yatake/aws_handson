"""チャンネル・配信・アーカイブの様子を見る（04・07 章）。

    python status.py              # チャンネルの設定と、いまの配信（状態・健康・視聴数）
    python status.py sessions     # 最近の配信のセッション（いつ始まり、いつ終わったか）
    python status.py archives     # 録画と MP4（アーカイブ）の状態、MediaConvert のジョブ
"""
import argparse

import boto3
from botocore.exceptions import ClientError

from stack_outputs import REGION, get

ivs = boto3.client("ivs", region_name=REGION)


def channel() -> None:
    ch = ivs.get_channel(arn=get("ChannelArn"))["channel"]
    print(f"チャンネル   : {ch['name']}（タイプ {ch['type']}・遅延 {ch['latencyMode']}・"
          f"録画 {'あり' if ch.get('recordingConfigurationArn') else 'なし'}）")
    print(f"再生 URL     : {ch['playbackUrl']}")
    try:
        stream = ivs.get_stream(channelArn=ch["arn"])["stream"]
        print(f"配信         : {stream['state']}（健康 {stream['health']}・視聴数 {stream.get('viewerCount', 0)}・"
              f"開始 {stream['startTime']:%H:%M:%S}）")
    except ClientError as e:
        if e.response["Error"]["Code"] == "ChannelNotBroadcasting":
            print("配信         : いまは配信していません（OFFLINE）")
        else:
            raise


def sessions() -> None:
    arn = get("ChannelArn")
    items = ivs.list_stream_sessions(channelArn=arn, maxResults=5).get("streamSessions", [])
    if not items:
        print("まだ配信したことがありません。")
    for s in items:
        end = f"{s['endTime']:%m/%d %H:%M:%S}" if s.get("endTime") else "（配信中）"
        print(f"{s['streamId']}  {s['startTime']:%m/%d %H:%M:%S} 〜 {end}  エラー {'あり' if s.get('hasErrorEvent') else 'なし'}")
    if items:
        detail = ivs.get_stream_session(channelArn=arn, streamId=items[0]["streamId"])["streamSession"]
        video = (detail.get("ingestConfiguration") or {}).get("video") or {}
        if video:
            print(f"\n直近の配信の入力: {video.get('videoWidth')}x{video.get('videoHeight')} "
                  f"{video.get('targetFramerate')} fps・{int(video.get('targetBitrate', 0)) // 1000} kbps・"
                  f"{video.get('avcProfile', '')} / キーフレーム間隔の設定は OBS・ffmpeg 側")
        for ev in detail.get("truncatedEvents", [])[:10]:
            print(f"  {ev['eventTime']:%H:%M:%S} {ev['name']} {ev.get('code', '')}")


def archives() -> None:
    table = boto3.resource("dynamodb", region_name=REGION).Table(get("TableName"))
    items = table.query(KeyConditionExpression="pk = :a", ExpressionAttributeValues={":a": "ARCHIVE"},
                        ScanIndexForward=False, Limit=10)["Items"]
    if not items:
        print("アーカイブはまだありません（配信を終えてから、Recording End まで 30 秒ほど待つ）。")
    for item in items:
        print(f"{item.get('startedAt', '')}  {item.get('status', ''):17} {int(item.get('durationMs', 0)) // 1000:5d} 秒  "
              f"{item.get('rendition', '')}  {item.get('mp4Key', '') or item.get('errorMessage', '')}")
    mc = boto3.client("mediaconvert", region_name=REGION)
    jobs = mc.list_jobs(MaxResults=5, Order="DESCENDING").get("Jobs", [])
    if jobs:
        print("\nMediaConvert のジョブ（新しい順）:")
    for job in jobs:
        timing = job.get("Timing", {})
        print(f"  {job['Id']}  {job['Status']:10} 作成 {timing.get('SubmitTime', ''):%H:%M:%S}"
              if timing.get("SubmitTime") else f"  {job['Id']}  {job['Status']}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="チャンネル・配信・アーカイブの様子を見る")
    parser.add_argument("command", nargs="?", default="channel", choices=["channel", "sessions", "archives"])
    args = parser.parse_args()
    {"channel": channel, "sessions": sessions, "archives": archives}[args.command]()
