"""方式 A: Amazon Textract で書類の文字（行）と表を読み取る（Step Functions から呼ばれる）。

- AnalyzeDocument（同期 API）に、TABLES（表）と LAYOUT（レイアウト）を指定する。
  日本語は「文字の検出・表・レイアウト」に対応しているが、FORMS（キーと値）と QUERIES（質問）は対応していない（01 章）。
- 結果の全体（Blocks）は大きいので S3 に置き、Step Functions には「要約」だけを返す（256 KB の制限）。
- 行ごとの信頼度（Confidence）と位置（BoundingBox）は、確認画面で色分けの枠を描くのに使う（06 章）。
"""
import json
import os
import time

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

import doc_fields

BUCKET_NAME = os.environ["BUCKET_NAME"]
FEATURES = [f.strip() for f in os.environ.get("TEXTRACT_FEATURES", "TABLES,LAYOUT").split(",") if f.strip()]

# 再試行は Step Functions の Retry で行う（どのエラーを何回やり直すかを見えるようにする）
textract = boto3.client("textract", config=Config(retries={"max_attempts": 1, "mode": "standard"}))
s3 = boto3.client("s3")


class Throttled(Exception):
    """呼び出しすぎ（東京の Textract の同期 API は、既定で 1 秒あたり 1 回）。少し待てば成功する。"""


class UnreadableDocument(Exception):
    """形式やページ数が対応していない書類。やり直しても直らない。"""


def table_rows(blocks: list[dict], by_id: dict) -> list[list[list[str]]]:
    """TABLE → CELL → WORD のつながりをたどり、表を「行 × 列の文字」にする。"""
    tables = []
    for b in blocks:
        if b["BlockType"] != "TABLE":
            continue
        cells = {}
        for rel in b.get("Relationships", []):
            if rel["Type"] != "CHILD":
                continue
            for cid in rel["Ids"]:
                cell = by_id.get(cid)
                if not cell or cell["BlockType"] != "CELL":
                    continue
                words = []
                for r2 in cell.get("Relationships", []):
                    if r2["Type"] == "CHILD":
                        words += [by_id[w]["Text"] for w in r2["Ids"] if by_id.get(w, {}).get("BlockType") == "WORD"]
                cells[(cell["RowIndex"], cell["ColumnIndex"])] = " ".join(words)
        if not cells:
            continue
        n_rows = max(r for r, _ in cells)
        n_cols = max(c for _, c in cells)
        tables.append([[cells.get((r, c), "") for c in range(1, n_cols + 1)] for r in range(1, n_rows + 1)])
    return tables


def handler(event, context):
    bucket, key, claim_id = event["bucket"], event["key"], event["claimId"]
    started = time.time()
    try:
        res = textract.analyze_document(
            Document={"S3Object": {"Bucket": bucket, "Name": key}},  # Textract は Lambda の権限で S3 を読む
            FeatureTypes=FEATURES,
        )
    except ClientError as e:
        code = e.response["Error"]["Code"]
        if code in ("ProvisionedThroughputExceededException", "ThrottlingException", "LimitExceededException",
                    "InternalServerError"):
            raise Throttled(f"{code}: {e}")
        if code in ("UnsupportedDocumentException", "BadDocumentException", "DocumentTooLargeException",
                    "InvalidParameterException", "InvalidS3ObjectException"):
            raise UnreadableDocument(f"{code}: {e}")
        raise
    elapsed_ms = int((time.time() - started) * 1000)

    blocks = res.get("Blocks", [])
    by_id = {b["Id"]: b for b in blocks}
    lines = []
    for b in blocks:
        if b["BlockType"] == "LINE" and b.get("Page", 1) == 1:
            box = b["Geometry"]["BoundingBox"]
            lines.append({
                "text": b.get("Text", ""),
                "confidence": round(b.get("Confidence", 0), 1),
                # 画像の幅・高さに対する割合（0〜1）。画面で枠を描くのに使う
                "box": {k.lower(): round(box[k], 4) for k in ("Left", "Top", "Width", "Height")},
            })
    tables = table_rows(blocks, by_id)
    parsed = doc_fields.parse_ocr(lines, tables)
    avg = round(sum(l["confidence"] for l in lines) / len(lines), 1) if lines else 0.0
    pages = res.get("DocumentMetadata", {}).get("Pages", 1)

    result = {
        "method": "textract",
        "api": "AnalyzeDocument",
        "features": FEATURES,
        "pages": pages,
        "elapsedMs": elapsed_ms,
        "avgConfidence": avg,
        "lines": lines,
        "tables": tables,
        "fields": parsed,  # 方式 A（ルールで取り出した項目）。07 章で方式 B と比べる
    }
    out_key = f"extracted/{claim_id}/textract.json"
    s3.put_object(Bucket=BUCKET_NAME, Key=out_key, Body=json.dumps(result, ensure_ascii=False).encode("utf-8"),
                  ContentType="application/json")
    # Textract の応答そのもの（Blocks）も残しておく（04 章で中身を見る）
    s3.put_object(Bucket=BUCKET_NAME, Key=f"extracted/{claim_id}/textract-raw.json",
                  Body=json.dumps(res, ensure_ascii=False, default=str).encode("utf-8"), ContentType="application/json")
    print(json.dumps({"claimId": claim_id, "pages": pages, "lines": len(lines), "tables": len(tables),
                      "avgConfidence": avg, "elapsedMs": elapsed_ms}))

    # Step Functions には要約だけを返す
    return {"failed": False, "key": out_key, "pages": pages, "lines": len(lines), "tables": len(tables),
            "avgConfidence": avg, "elapsedMs": elapsed_ms}
