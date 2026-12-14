"""手順書を S3 にアップロードして、ナレッジベースに取り込む（同期する）スクリプト

使い方（tools フォルダで、venv を有効にしてから）:
  python sync_manuals.py              # ../manuals の変更をアップロードして、同期する
  python sync_manuals.py --delete     # 手元にないファイルを S3 からも削除してから同期する
  python sync_manuals.py --sync-only  # アップロードせずに、同期（Ingestion Job）だけ行う

流れ:
  ① ../manuals の *.md と *.md.metadata.json を S3 の manuals/ にアップロード（変更があるものだけ）
  ② データソースの Ingestion Job（取り込みジョブ）を開始
  ③ 完了するまで 5 秒ごとに状態を確認し、結果（件数）を表示
"""

import argparse
import hashlib
import pathlib
import time

import boto3

from stack_outputs import REGION, get_outputs

PREFIX = "manuals/"
MANUALS_DIR = pathlib.Path(__file__).resolve().parent.parent / "manuals"


def md5_of(path):
    return hashlib.md5(path.read_bytes()).hexdigest()


def upload(s3, bucket, delete):
    files = sorted(p for p in MANUALS_DIR.iterdir() if p.name.endswith((".md", ".md.metadata.json")))
    if not files:
        raise SystemExit(f"{MANUALS_DIR} に手順書がありません")

    # S3 にすでにあるファイルの一覧（ETag = 中身の MD5）
    remote = {}
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=PREFIX):
        for obj in page.get("Contents", []):
            remote[obj["Key"]] = obj["ETag"].strip('"')

    changed = 0
    for path in files:
        key = PREFIX + path.name
        if remote.get(key) == md5_of(path):
            continue  # 中身が同じなのでアップロードしない
        content_type = "text/markdown; charset=utf-8" if path.suffix == ".md" else "application/json"
        s3.upload_file(str(path), bucket, key, ExtraArgs={"ContentType": content_type})
        print(f"  アップロード: {key}")
        changed += 1

    if delete:
        local_keys = {PREFIX + p.name for p in files}
        for key in sorted(set(remote) - local_keys):
            s3.delete_object(Bucket=bucket, Key=key)
            print(f"  S3 から削除: {key}")
            changed += 1

    print(f"① アップロード完了（変更 {changed} 件 / 手元のファイル {len(files)} 件）")


def ingest(agent, kb_id, ds_id, wait):
    job = agent.start_ingestion_job(knowledgeBaseId=kb_id, dataSourceId=ds_id,
                                    description="sync_manuals.py から実行")["ingestionJob"]
    job_id = job["ingestionJobId"]
    print(f"② 取り込みジョブを開始しました: {job_id}")
    if not wait:
        return

    while True:
        job = agent.get_ingestion_job(knowledgeBaseId=kb_id, dataSourceId=ds_id,
                                      ingestionJobId=job_id)["ingestionJob"]
        status = job["status"]
        print(f"   状態: {status}")
        if status in ("COMPLETE", "FAILED", "STOPPED"):
            break
        time.sleep(5)

    stats = job.get("statistics", {})
    print("③ 結果")
    print(f"   スキャンした文書        : {stats.get('numberOfDocumentsScanned', 0)}")
    print(f"   スキャンしたメタデータ  : {stats.get('numberOfMetadataDocumentsScanned', 0)}")
    print(f"   新しく取り込んだ文書    : {stats.get('numberOfNewDocumentsIndexed', 0)}")
    print(f"   更新した文書            : {stats.get('numberOfModifiedDocumentsIndexed', 0)}")
    print(f"   削除した文書            : {stats.get('numberOfDocumentsDeleted', 0)}")
    print(f"   失敗した文書            : {stats.get('numberOfDocumentsFailed', 0)}")
    for reason in job.get("failureReasons", []):
        print(f"   失敗の理由: {reason}")
    if status != "COMPLETE":
        raise SystemExit(1)


def main():
    parser = argparse.ArgumentParser(description="手順書を S3 にアップロードして、ナレッジベースに同期する")
    parser.add_argument("--delete", action="store_true", help="手元にないファイルを S3 から削除する")
    parser.add_argument("--sync-only", action="store_true", help="アップロードせずに同期だけ行う")
    parser.add_argument("--no-wait", action="store_true", help="取り込みジョブの完了を待たない")
    args = parser.parse_args()

    outputs = get_outputs()
    s3 = boto3.client("s3", region_name=REGION)
    agent = boto3.client("bedrock-agent", region_name=REGION)

    if not args.sync_only:
        upload(s3, outputs["DocsBucketName"], args.delete)
    ingest(agent, outputs["KnowledgeBaseId"], outputs["DataSourceId"], not args.no_wait)


if __name__ == "__main__":
    main()
