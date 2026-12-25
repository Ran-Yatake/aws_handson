"""イメージのビルドを待つカスタムリソース（07 章）。

cdk deploy の途中で CodeBuild を 1 回動かし、イメージが ECR に入るまで待ちます。
（ECS のサービスを作る前に、イメージが必要なため）

- on_event:    ビルドを始める（スタックを作るときと、app/ の中身が変わったとき）
- is_complete: ビルドが終わったかを確かめる（CDK の Provider が 15 秒ごとに呼ぶ）
"""
import json

import boto3

codebuild = boto3.client("codebuild")


def on_event(event, context):
    print(json.dumps({"requestType": event["RequestType"], "physicalId": event.get("PhysicalResourceId")}))
    if event["RequestType"] == "Delete":
        return {"PhysicalResourceId": event["PhysicalResourceId"]}  # イメージは ECR ごと消えるので、何もしない

    # 何をビルドするか（app/ の中身・タグ・季節）は、プロジェクトの側に設定してある
    build = codebuild.start_build(projectName=event["ResourceProperties"]["ProjectName"])["build"]
    print(f"ビルドを始めました: {build['id']}")
    return {"PhysicalResourceId": build["id"]}


def is_complete(event, context):
    if event["RequestType"] == "Delete":
        return {"IsComplete": True}
    build_id = event["PhysicalResourceId"]
    build = codebuild.batch_get_builds(ids=[build_id])["builds"][0]
    status = build["buildStatus"]
    print(f"ビルドの状態: {status}（{build.get('currentPhase')}）")
    if status == "IN_PROGRESS":
        return {"IsComplete": False}
    if status != "SUCCEEDED":
        raise RuntimeError(f"ビルドが {status} で終わりました。CodeBuild のビルド履歴のログを確認してください: {build_id}")
    return {"IsComplete": True}
