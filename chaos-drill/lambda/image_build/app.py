"""アプリのイメージを作るカスタムリソース（03 章）。

cdk deploy の途中で CodeBuild を動かし、終わるまで待ってから、
できたイメージの URI を CloudFormation に返します。

- on_event:    ビルドを始める（Create と、app/ が変わったときの Update）
- is_complete: ビルドが終わったかを 30 秒ごとに確かめる（CDK の Provider が呼ぶ）
"""
import json

import boto3

codebuild = boto3.client("codebuild")


def on_event(event, context):
    print(json.dumps({"requestType": event["RequestType"], "physicalId": event.get("PhysicalResourceId")}))
    if event["RequestType"] == "Delete":
        # 何もしない（イメージは ECR に残り、cdk destroy で ECR ごと消える）
        return {"PhysicalResourceId": event["PhysicalResourceId"]}

    props = event["ResourceProperties"]
    if event["RequestType"] == "Update" and props.get("ImageTag") == event.get("OldResourceProperties", {}).get("ImageTag"):
        # タグが同じ（app/ が変わっていない）なら、作り直さない（前のビルドの ID のまま。is_complete はその結果を見る）
        return {"PhysicalResourceId": event["PhysicalResourceId"]}

    res = codebuild.start_build(
        projectName=props["ProjectName"],
        environmentVariablesOverride=[{"name": "IMAGE_TAG", "value": props["ImageTag"], "type": "PLAINTEXT"}],
    )
    build_id = res["build"]["id"]
    print(f"イメージのビルドを始めました: {build_id}")
    return {"PhysicalResourceId": build_id}


def is_complete(event, context):
    if event["RequestType"] == "Delete":
        return {"IsComplete": True}

    props = event["ResourceProperties"]
    image_uri = f"{props['RepositoryUri']}:{props['ImageTag']}"
    build_id = event["PhysicalResourceId"]
    build = codebuild.batch_get_builds(ids=[build_id])["builds"][0]
    status = build["buildStatus"]
    print(f"ビルドの状態: {status}（{build.get('currentPhase')}）")
    if status == "IN_PROGRESS":
        return {"IsComplete": False}
    if status != "SUCCEEDED":
        raise RuntimeError(f"イメージのビルドが {status} で終わりました。CodeBuild のビルド履歴でログを確認してください: {build_id}")
    return {"IsComplete": True, "Data": {"ImageUri": image_uri, "ImageTag": props["ImageTag"]}}
