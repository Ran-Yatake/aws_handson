"""録画を「見逃し配信」用の MP4 にする（07 章）。EventBridge から 2 種類のイベントで呼ばれます。

1. IVS Recording State Change（Recording End）
   → 録画の events/recording-ended.json を読み、いちばん解像度の高いレンディションの
     プレイリスト（HLS）を入力にして、MediaConvert のジョブを作る
2. MediaConvert Job State Change（COMPLETE / ERROR）
   → DynamoDB のアーカイブの状態を更新し、終わったことを SNS で知らせる

MediaConvert は「出力の分数」で課金されます。長すぎる録画は変換しない（MAX_ARCHIVE_MINUTES）ようにしています。
"""
import json
import os
import time

import boto3

TABLE_NAME = os.environ["TABLE_NAME"]
JOB_TEMPLATE = os.environ["JOB_TEMPLATE_NAME"]
MEDIACONVERT_ROLE_ARN = os.environ["MEDIACONVERT_ROLE_ARN"]
TOPIC_ARN = os.environ.get("TOPIC_ARN", "")
PROJECT = os.environ.get("PROJECT", "live-streaming")
MAX_ARCHIVE_MINUTES = int(os.environ.get("MAX_ARCHIVE_MINUTES", "30"))
ARCHIVE_TTL_DAYS = 30

s3 = boto3.client("s3")
# MediaConvert は、以前はアカウントごとのエンドポイント（DescribeEndpoints）が必要でしたが、
# 今はリージョンのエンドポイントにそのまま送れます
mediaconvert = boto3.client("mediaconvert")
sns = boto3.client("sns")
table = boto3.resource("dynamodb").Table(TABLE_NAME)


def read_json(bucket: str, key: str) -> dict:
    body = s3.get_object(Bucket=bucket, Key=key)["Body"].read()
    return json.loads(body)


def pick_rendition(metadata: dict) -> tuple[str, dict]:
    """recording-ended.json から、いちばん高い解像度のレンディションのプレイリストを選ぶ。
    パスは決め打ちしない（IVS のドキュメントでも「メタデータの JSON を見る」ように書かれている）。"""
    hls = metadata["media"]["hls"]
    renditions = [r for r in hls.get("renditions", []) if r.get("resolution_height")]
    if not renditions:
        raise ValueError("映像のレンディションがありません")
    best = max(renditions, key=lambda r: r["resolution_height"])
    return f"{hls['path']}/{best['path']}/{best['playlist']}", best


def archive_key(started_at: str, session_id: str) -> dict:
    return {"pk": "ARCHIVE", "sk": f"{started_at}#{session_id}"}


def notify(subject: str, message: str) -> None:
    if TOPIC_ARN:
        sns.publish(TopicArn=TOPIC_ARN, Subject=subject[:100], Message=message)


def on_recording_end(event: dict) -> dict:
    detail = event["detail"]
    bucket = detail["recording_s3_bucket_name"]
    prefix = detail["recording_s3_key_prefix"]
    session_id = detail.get("recording_session_id") or detail.get("stream_id", "unknown")
    duration_ms = int(detail.get("recording_duration_ms", 0))

    metadata = read_json(bucket, f"{prefix}/events/recording-ended.json")
    started_at = metadata.get("recording_started_at", event.get("time", ""))
    playlist, rendition = pick_rendition(metadata)
    thumb = metadata.get("media", {}).get("latest_thumbnail", {}).get("path")
    item = {
        **archive_key(started_at, session_id),
        "sessionId": session_id,
        "startedAt": started_at,
        "durationMs": duration_ms,
        "prefix": prefix,
        "input": f"s3://{bucket}/{prefix}/{playlist}",
        "rendition": f"{rendition.get('resolution_width')}x{rendition.get('resolution_height')}",
        "expiresAt": int(time.time()) + ARCHIVE_TTL_DAYS * 86400,
    }
    if thumb:
        item["thumbnailKey"] = f"{prefix}/{thumb}"

    # ★ 費用の安全装置: 長すぎる録画は変換しない（MediaConvert は出力の分数で課金される）
    if duration_ms > MAX_ARCHIVE_MINUTES * 60 * 1000:
        item["status"] = "SKIPPED_TOO_LONG"
        table.put_item(Item=item)
        print(json.dumps({"skipped": session_id, "durationMs": duration_ms}))
        return {"status": "SKIPPED_TOO_LONG"}

    # ジョブテンプレート（CDK で作った出力の設定）を読み、入力と出力先だけを足してジョブを作る
    template = mediaconvert.get_job_template(Name=JOB_TEMPLATE)["JobTemplate"]
    settings = template["Settings"]
    inputs = settings.get("Inputs") or [{}]
    inputs[0]["FileInput"] = item["input"]
    settings["Inputs"] = inputs[:1]
    destination = f"s3://{bucket}/archives/{session_id}/"
    for group in settings["OutputGroups"]:
        group["OutputGroupSettings"]["FileGroupSettings"]["Destination"] = destination

    job = mediaconvert.create_job(
        Role=MEDIACONVERT_ROLE_ARN,
        Settings=settings,
        # UserMetadata は、完了のイベント（MediaConvert Job State Change）にそのまま付いてくる
        UserMetadata={"project": PROJECT, "pk": item["pk"], "sk": item["sk"], "sessionId": session_id},
    )["Job"]
    item.update({"status": "SUBMITTED", "jobId": job["Id"], "destination": destination})
    table.put_item(Item=item)
    print(json.dumps({"submitted": job["Id"], "input": item["input"], "durationMs": duration_ms}))
    return {"status": "SUBMITTED", "jobId": job["Id"]}


def on_job_state_change(event: dict) -> dict:
    detail = event["detail"]
    meta = detail.get("userMetadata", {})
    status = detail.get("status")
    key = {"pk": meta["pk"], "sk": meta["sk"]}
    if status == "COMPLETE":
        # 出力のファイルの場所は、イベントの outputGroupDetails に入っている（s3://バケット/キー）
        paths = [
            p
            for g in detail.get("outputGroupDetails", [])
            for o in g.get("outputDetails", [])
            for p in o.get("outputFilePaths", [])
        ]
        mp4 = next((p for p in paths if p.endswith(".mp4")), "")
        mp4_key = mp4.split("/", 3)[3] if mp4.startswith("s3://") else ""
        table.update_item(
            Key=key,
            UpdateExpression="SET #s = :s, mp4Key = :k, finishedAt = :t",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={":s": "COMPLETE", ":k": mp4_key, ":t": event.get("time", "")},
        )
        notify("【ほしぞらライブ】見逃し配信ができました",
               f"録画（{meta.get('sessionId')}）を MP4 に変換しました。\n視聴ページの「見逃し配信」から見られます。\n{mp4}")
    else:
        reason = f"{detail.get('errorCode', '')} {detail.get('errorMessage', '')}".strip()
        table.update_item(
            Key=key,
            UpdateExpression="SET #s = :s, errorMessage = :e",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={":s": "ERROR", ":e": reason[:500]},
        )
        notify("【ほしぞらライブ】アーカイブの変換に失敗しました", f"{meta.get('sessionId')}: {reason}")
    print(json.dumps({"jobId": detail.get("jobId"), "status": status}))
    return {"status": status}


def handler(event, context):
    source = event.get("source")
    if source == "aws.ivs" and event.get("detail", {}).get("recording_status") == "Recording End":
        return on_recording_end(event)
    if source == "aws.mediaconvert":
        return on_job_state_change(event)
    print(json.dumps({"ignored": event.get("detail-type")}))
    return {"status": "IGNORED"}
