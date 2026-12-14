"""初回のイメージを作るカスタムリソース（03 章）。

ECS のサービスを作る前に、ECR にアプリのイメージが 1 つ必要です（鶏と卵の問題）。
cdk deploy の途中で CodeBuild を 1 回動かし、終わるまで待ってから、
できたイメージの URI を CloudFormation に返します。

- on_event:    ビルドを始める（Create のときだけ）
- is_complete: ビルドが終わったかを 30 秒ごとに確かめる（CDK の Provider が呼ぶ）
"""
import json

import boto3

codebuild = boto3.client("codebuild")


def on_event(event, context):
    print(json.dumps({"requestType": event["RequestType"], "physicalId": event.get("PhysicalResourceId")}))
    if event["RequestType"] != "Create":
        # Update・Delete では何もしない（イメージは ECR に残り、cdk destroy で ECR ごと消える）
        return {"PhysicalResourceId": event["PhysicalResourceId"]}

    props = event["ResourceProperties"]
    res = codebuild.start_build(
        projectName=props["ProjectName"],
        # パイプライン用のプロジェクトを、今回だけ CodeCommit から直接読むように上書きする
        sourceTypeOverride="CODECOMMIT",
        sourceLocationOverride=props["RepositoryCloneUrl"],
        sourceVersion=props["Branch"],
        artifactsOverride={"type": "NO_ARTIFACTS"},
    )
    build_id = res["build"]["id"]
    print(f"初回ビルドを始めました: {build_id}")
    return {"PhysicalResourceId": build_id}


def is_complete(event, context):
    if event["RequestType"] == "Delete":
        return {"IsComplete": True}

    build_id = event["PhysicalResourceId"]
    build = codebuild.batch_get_builds(ids=[build_id])["builds"][0]
    status = build["buildStatus"]
    print(f"初回ビルドの状態: {status}（{build.get('currentPhase')}）")
    if status == "IN_PROGRESS":
        return {"IsComplete": False}
    if status != "SUCCEEDED":
        raise RuntimeError(
            f"初回ビルドが {status} で終わりました。CodeBuild のビルド履歴でログを確認してください: {build_id}"
        )

    exported = {v["name"]: v["value"] for v in build.get("exportedEnvironmentVariables", [])}
    if "IMAGE_URI" not in exported:
        raise RuntimeError("buildspec.yml の exported-variables に IMAGE_URI がありません")
    return {"IsComplete": True, "Data": {"ImageUri": exported["IMAGE_URI"], "ImageTag": exported["IMAGE_TAG"]}}
