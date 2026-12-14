"""デプロイの前に、この教材で使うサービスが自分のアカウントで使えるかを確かめる（02 章）。

    python check_services.py

1. Bedrock: infra/cdk.json の modelId に、短い質問をする（初回はモデルの利用開始の処理が行われる）
2. Textract: samples/01_receipt_ok.png の文字を読む（DetectDocumentText。1 ページ分の費用がかかる）
3. SES: アカウントがサンドボックスかどうか、送信元のアドレスが検証済みかどうか
"""
import json
import sys
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

import stack_outputs

REGION = stack_outputs.REGION
SAMPLE = Path(__file__).resolve().parent / "samples" / "01_receipt_ok.png"


def check_bedrock() -> bool:
    model_id = stack_outputs.context("modelId", "jp.anthropic.claude-haiku-5-5")
    extra = stack_outputs.context("modelAdditionalFields", {}) or {}
    print(f"① Bedrock: {model_id}")
    body = {"anthropic_version": "bedrock-2023-05-31", "max_tokens": 50,
            "messages": [{"role": "user", "content": "「準備できました」とだけ答えてください。"}], **extra}
    try:
        res = boto3.client("bedrock-runtime", region_name=REGION).invoke_model(modelId=model_id, body=json.dumps(body))
    except ClientError as e:
        print(f"   NG {e.response['Error']['Code']}: {e.response['Error']['Message']}")
        print("   → 02 章の「Bedrock のモデルを使えるようにする」を確認してください。")
        return False
    payload = json.loads(res["body"].read())
    text = "".join(b.get("text", "") for b in payload.get("content", []) if b.get("type") == "text").strip()
    u = payload.get("usage", {})
    print(f"   OK 応答: {text}  (入力 {u.get('input_tokens')} / 出力 {u.get('output_tokens')} トークン)")
    return True


def check_textract() -> bool:
    print("② Textract: DetectDocumentText（東京リージョン）")
    if not SAMPLE.exists():
        print("   スキップ: samples/01_receipt_ok.png がありません（先に python make_samples.py）")
        return False
    try:
        res = boto3.client("textract", region_name=REGION).detect_document_text(Document={"Bytes": SAMPLE.read_bytes()})
    except ClientError as e:
        print(f"   NG {e.response['Error']['Code']}: {e.response['Error']['Message']}")
        return False
    lines = [b for b in res["Blocks"] if b["BlockType"] == "LINE"]
    avg = sum(b["Confidence"] for b in lines) / max(len(lines), 1)
    print(f"   OK {len(lines)} 行を読み取りました（平均の信頼度 {avg:.1f}）。最初の 3 行:")
    for b in lines[:3]:
        print(f"      {b['Confidence']:5.1f}  {b['Text']}")
    return True


def check_ses() -> bool:
    sender = stack_outputs.context("senderEmail", "") or ""
    print("③ SES（Amazon Simple Email Service）")
    ses = boto3.client("sesv2", region_name=REGION)
    try:
        acct = ses.get_account()
    except ClientError as e:
        print(f"   NG {e.response['Error']['Code']}")
        return False
    prod = acct.get("ProductionAccessEnabled")
    quota = acct.get("SendQuota", {})
    print(f"   本番アクセス: {'あり' if prod else 'なし（サンドボックス）'}  "
          f"24 時間の上限 {quota.get('Max24HourSend')} 通・1 秒あたり {quota.get('MaxSendRate')} 通")
    if not sender:
        print("   送信元（cdk.json の senderEmail）が空です。メールを使わない場合はこのままで実習できます。")
        return True
    try:
        ident = ses.get_email_identity(EmailIdentity=sender)
        print(f"   {sender}: 検証 {'済み' if ident.get('VerifiedForSendingStatus') else 'まだ（届いたメールのリンクを開く）'}")
    except ses.exceptions.NotFoundException:
        print(f"   {sender}: まだ ID がありません（03 章の cdk deploy で作られ、確認のメールが届きます）")
    return True


if __name__ == "__main__":
    print(f"リージョン: {REGION}\n")
    results = [check_bedrock(), check_textract(), check_ses()]
    sys.exit(0 if all(results) else 1)
