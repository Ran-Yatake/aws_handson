"""1 件の申請について、2 つの方式の読み取り結果を並べて見る（04 章）。S3 と DynamoDB を直接読む。

    python show.py <claimId>            # OCR の行・2 つの方式の項目・最終的な値と信頼度
    python show.py <claimId> --raw      # Textract の応答（Blocks）の最初のいくつかも表示する
    python show.py --latest             # いちばん新しい申請
"""
import argparse
import json

import boto3
from boto3.dynamodb.conditions import Key

import stack_outputs

REGION = stack_outputs.REGION
LOW = 90  # この値より低い OCR の行に印を付ける


def read_json(s3, bucket: str, key: str) -> dict:
    try:
        return json.loads(s3.get_object(Bucket=bucket, Key=key)["Body"].read())
    except s3.exceptions.NoSuchKey:
        return {}


def latest_claim(table) -> str:
    # 学習用: テーブル全体を読む（Scan）。件数が多い本番では索引（GSI）を使う
    items = table.scan(ProjectionExpression="claimId, createdAt, sk")["Items"]
    metas = sorted((i for i in items if i.get("sk") == "META"), key=lambda i: i.get("createdAt", ""))
    if not metas:
        raise SystemExit("申請がまだありません。")
    return metas[-1]["claimId"]


def main():
    parser = argparse.ArgumentParser(description="読み取り結果を並べて見る")
    parser.add_argument("claim_id", nargs="?")
    parser.add_argument("--latest", action="store_true")
    parser.add_argument("--raw", action="store_true")
    args = parser.parse_args()
    s3 = boto3.client("s3", region_name=REGION)
    table = boto3.resource("dynamodb", region_name=REGION).Table(stack_outputs.get("TableName"))
    bucket = stack_outputs.get("BucketName")
    claim_id = latest_claim(table) if args.latest or not args.claim_id else args.claim_id

    meta = table.get_item(Key={"pk": f"CLAIM#{claim_id}", "sk": "META"}).get("Item")
    if not meta:
        raise SystemExit(f"申請 {claim_id} が見つかりません。")
    tex = read_json(s3, bucket, f"extracted/{claim_id}/textract.json")
    bed = read_json(s3, bucket, f"extracted/{claim_id}/bedrock.json")
    print(f"申請 {claim_id}  ファイル {meta.get('fileName')}  状態 {meta.get('status')}  行き先 {meta.get('decision')}")

    print("\n■ 方式 A: Textract（AnalyzeDocument）の行と信頼度")
    if tex:
        print(f"  ページ {tex['pages']}  行 {len(tex['lines'])}  表 {len(tex['tables'])}  平均の信頼度 {tex['avgConfidence']}"
              f"  時間 {tex['elapsedMs']} ms")
        for line in tex["lines"]:
            mark = "★" if line["confidence"] < LOW else " "
            print(f"  {mark} {line['confidence']:5.1f}  {line['text']}")
        for t, table_rows in enumerate(tex["tables"], 1):
            print(f"  表 {t}:")
            for row in table_rows:
                print("    | " + " | ".join(row) + " |")
    else:
        print("  （結果なし。Textract が失敗したか、まだ処理中です）")

    print("\n■ 項目の比較（A = Textract + ルール / B = Bedrock / 最終 = 検証に使った値）")
    fa, fb = tex.get("fields", {}) if tex else {}, bed.get("fields", {}) if bed else {}
    final = json.loads(meta.get("fieldsJson") or "{}")
    conf = json.loads(meta.get("confidenceJson") or "{}")
    keys = [("doc_type", "doc_type"), ("vendor", "vendor"), ("date", "issue_date"), ("total", "total"),
            ("tax", "tax"), ("registration_number", "registration_number")]
    print(f"  {'項目':20} {'A':28} {'B':28} {'最終':28} 信頼度  根拠")
    for k, kb in keys:
        print(f"  {k:20} {str(fa.get(k))[:27]:28} {str(fb.get(kb))[:27]:28} {str(final.get(k))[:27]:28} "
              f"{str(conf.get('values', {}).get(k, '')):>6}  {conf.get('sources', {}).get(k, '')}")
    print(f"  {'明細の行数':18} {len(fa.get('items') or []):<28} {len(fb.get('items') or []):<28} {len(final.get('items') or [])}")
    if bed:
        print(f"\n  B のモデル {bed['modelId']}  時間 {bed['elapsedMs']} ms  入力 {bed['usage']['inputTokens']} / "
              f"出力 {bed['usage']['outputTokens']} トークン")
        print(f"  B が「自信がない」とした項目: {bed.get('uncertain') or '（なし）'}  メモ: {bed.get('notes') or '-'}")

    print("\n■ 理由（issues）")
    for i in json.loads(meta.get("issuesJson") or "[]"):
        print(f"  [{i['severity']:6}] {i['code']:18} {i['message']}")

    lines = table.query(KeyConditionExpression=Key("pk").eq(f"CLAIM#{claim_id}") & Key("sk").begins_with("LINE#"))["Items"]
    print(f"\n■ DynamoDB の明細（{len(lines)} 行）")
    for it in lines:
        print(f"  {it['sk']}  {it.get('name')}  {it.get('quantity', '')} × {it.get('unit_price', '')} = {it.get('amount')}")

    if args.raw:
        raw = read_json(s3, bucket, f"extracted/{claim_id}/textract-raw.json")
        print("\n■ Textract の応答（Blocks の最初の 3 つ）")
        print(json.dumps(raw.get("Blocks", [])[:3], ensure_ascii=False, indent=2))
        print(f"  … Blocks は全部で {len(raw.get('Blocks', []))} 個")


if __name__ == "__main__":
    main()
