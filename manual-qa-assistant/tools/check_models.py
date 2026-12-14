"""この教材で使う 2 つのモデルを、自分の PC から 1 回ずつ呼び出して確認するスクリプト（02 章）

使い方（tools フォルダで、venv を有効にしてから）:
  python check_models.py

確認すること:
  ① 回答生成モデル（Claude。infra/cdk.json の generationModelId）に Converse API で話しかける
  ② 埋め込みモデル（Titan Text Embeddings V2）で文章をベクトルにする

モデルは「最初に呼び出したとき」に利用が開始されます。Lambda のロールにはそのための権限がないので、
デプロイの前に、自分（AWS Marketplace の権限を持つユーザー）で 1 回呼び出しておきます。
"""

import json
import pathlib

import boto3
from botocore.exceptions import ClientError

CDK_JSON = pathlib.Path(__file__).resolve().parent.parent / "infra" / "cdk.json"


def main():
    context = json.loads(CDK_JSON.read_text(encoding="utf-8"))["context"]
    region = context["region"]
    model_id = context["generationModelId"]
    extra = context.get("generationAdditionalFields") or {}
    embedding_id = context["embeddingModelId"]
    runtime = boto3.client("bedrock-runtime", region_name=region)

    print(f"リージョン: {region}")
    print(f"① 回答生成モデル: {model_id}")
    try:
        request = {
            "modelId": model_id,
            "messages": [{"role": "user", "content": [{"text": "「準備できました」とだけ返してください。"}]}],
            "inferenceConfig": {"maxTokens": 100},  # 出力の上限は必ず指定する
        }
        if extra:
            request["additionalModelRequestFields"] = extra
        res = runtime.converse(**request)
        text = "".join(b["text"] for b in res["output"]["message"]["content"] if "text" in b)
        print(f"   OK 応答: {text.strip()}  (入力 {res['usage']['inputTokens']} / 出力 {res['usage']['outputTokens']} トークン)")
    except ClientError as err:
        explain(err)

    print(f"② 埋め込みモデル: {embedding_id}")
    try:
        res = runtime.invoke_model(
            modelId=embedding_id,
            body=json.dumps({"inputText": "宿泊費の上限", "dimensions": context["embeddingDimensions"]}),
        )
        vector = json.loads(res["body"].read())["embedding"]
        preview = ", ".join(f"{v:.3f}" for v in vector[:4])
        print(f"   OK {len(vector)} 次元のベクトル: [{preview}, …]")
    except ClientError as err:
        explain(err)


def explain(err):
    code = err.response["Error"]["Code"]
    print(f"   NG {code}: {err.response['Error']['Message']}")
    if code == "AccessDeniedException":
        print("   → 02 章「6. モデルの利用を開始する」を確認してください（Marketplace の権限・支払い方法・ユースケースの提出）")
    elif code == "ValidationException":
        print("   → モデル ID・リージョン・infra/cdk.json の generationAdditionalFields を確認してください（09 章）")
    elif code == "ResourceNotFoundException":
        print("   → モデルの提供が終了した可能性があります。09 章「モデルを変更する」を参照してください")


if __name__ == "__main__":
    main()
