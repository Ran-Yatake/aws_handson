"""読み取った結果をまとめ、規程のルールで検証する（Step Functions から呼ばれる）。

1. 方式 B（Bedrock）の結果を基本にし、使えなければ方式 A（Textract + ルール）の結果を使う
2. 項目ごとの信頼度を決める（OCR の文字に裏付けがあるか）
3. 規程のルール（expense_rules.py）と、二重提出のチェック（DynamoDB）を行う
4. 結果を DynamoDB（申請・明細・監査ログ）に書き、行き先（自動承認 / 人の確認 / 自動差し戻し）を返す
"""
import hashlib
import json
import os
import secrets
from datetime import datetime, timezone

import boto3
from botocore.exceptions import ClientError

import doc_fields
import expense_rules as rules

TABLE_NAME = os.environ["TABLE_NAME"]
BUCKET_NAME = os.environ["BUCKET_NAME"]

s3 = boto3.client("s3")
table = boto3.resource("dynamodb").Table(TABLE_NAME)

# 二重提出のチェックで「もう有効ではない」とみなす申請の状態（差し戻し・失敗した申請は出し直してよい）
INACTIVE = {"RETURNED", "FAILED"}


class ExtractionFailed(Exception):
    """2 つの方式のどちらでも読み取れなかった。"""


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def read_json(key: str | None) -> dict | None:
    if not key:
        return None
    return json.loads(s3.get_object(Bucket=BUCKET_NAME, Key=key)["Body"].read())


def audit(claim_id: str, action: str, detail: dict, actor: str = "validate") -> None:
    """監査ログ（追記だけ。書き換えない）。"""
    at = now_iso()
    table.put_item(Item={
        "pk": f"CLAIM#{claim_id}", "sk": f"AUDIT#{at}#{secrets.token_hex(2)}",
        "at": at, "actor": actor, "action": action,
        "detail": json.dumps(detail, ensure_ascii=False)[:4000],
    })


def claim_key(claim_id: str, kind: str, value: str) -> str | None:
    """「この値は、すでに有効な別の申請で使われているか」を DynamoDB の条件付き書き込みで調べる。
    使われていなければ自分の申請 ID を登録し、None を返す。使われていれば、その申請 ID を返す。"""
    pk = f"{kind}#{value}"
    try:
        table.put_item(
            Item={"pk": pk, "sk": "KEY", "claimId": claim_id, "at": now_iso()},
            ConditionExpression="attribute_not_exists(pk) OR claimId = :me",
            ExpressionAttributeValues={":me": claim_id},
        )
        return None
    except ClientError as e:
        if e.response["Error"]["Code"] != "ConditionalCheckFailedException":
            raise
    other = table.get_item(Key={"pk": pk, "sk": "KEY"})["Item"]["claimId"]
    meta = table.get_item(Key={"pk": f"CLAIM#{other}", "sk": "META"}, ProjectionExpression="#s",
                          ExpressionAttributeNames={"#s": "status"}).get("Item") or {}
    if meta.get("status") in INACTIVE or not meta:
        # 前の申請は差し戻し・失敗で終わっている → 上書きして自分の申請にする
        table.put_item(Item={"pk": pk, "sk": "KEY", "claimId": claim_id, "at": now_iso()})
        return None
    return other


def duplicate_issues(claim_id: str, sha256: str, fields: dict) -> list[dict]:
    issues = []
    # D1 同じファイル（中身のハッシュが同じ）→ 自動で差し戻す
    other = claim_key(claim_id, "FILEHASH", sha256)
    if other:
        issues.append(rules.issue("DUPLICATE_FILE", "RETURN", f"同じファイルが申請 {other} ですでに提出されています", "file"))
    # D2 ファイルは違うが、発行者・日付・合計が同じ（撮り直した同じ領収書かもしれない）→ 人が確認する
    if fields.get("vendor") and fields.get("date") and fields.get("total") is not None:
        content = f"{doc_fields.compact(fields['vendor'])}|{fields['date']}|{fields['total']}"
        digest = hashlib.sha256(content.encode("utf-8")).hexdigest()[:32]
        other2 = claim_key(claim_id, "DOCKEY", digest)
        if other2 and other2 != other:
            issues.append(rules.issue("DUPLICATE_SUSPECT", "REVIEW",
                                      f"発行者・日付・合計が同じ申請 {other2} があります（二重申請の疑い）", "file"))
    return issues


def handler(event, context):
    claim_id, key = event["claimId"], event["key"]
    ocr, llm = event.get("ocr") or {}, event.get("llm") or {}

    tex = None if ocr.get("failed") else read_json(ocr.get("key"))
    bed = None if llm.get("failed") else read_json(llm.get("key"))
    if not tex and not bed:
        raise ExtractionFailed(f"both methods failed: ocr={ocr.get('error')} llm={llm.get('error')}")

    lines = (tex or {}).get("lines", [])
    extra: list[dict] = []
    if bed:
        fields = rules.normalize_fields(bed["fields"])
        uncertain = ["date" if u == "issue_date" else u for u in bed.get("uncertain", [])]
        source = "bedrock"
    else:
        # 方式 B が使えないときは、方式 A（Textract + ルール）の結果で続ける。必ず人が確認する
        fields = rules.normalize_fields(tex["fields"])
        uncertain = []
        source = "textract-rules"
        extra.append(rules.issue("LLM_UNAVAILABLE", "REVIEW",
                                 f"生成 AI で読み取れなかったため、OCR のルールで読み取りました（{llm.get('error')}）", None))
    if not tex:
        extra.append(rules.issue("OCR_UNAVAILABLE", "INFO", f"OCR が使えなかったため、信頼度は参考値です（{ocr.get('error')}）", None))

    conf = doc_fields.field_confidence(fields, lines, uncertain)

    meta = table.get_item(Key={"pk": f"CLAIM#{claim_id}", "sk": "META"})["Item"]
    submitted = datetime.fromisoformat(meta["createdAt"]).astimezone(rules.JST).date()
    claim = {k: meta.get(k) for k in ("category", "purpose", "attendees", "preApproved", "hostIsManager")}

    data = s3.get_object(Bucket=BUCKET_NAME, Key=key)["Body"].read()
    sha256 = hashlib.sha256(data).hexdigest()

    issues = extra + rules.check(fields, claim, conf["values"], submitted) + duplicate_issues(claim_id, sha256, fields)
    decision = rules.decide(issues)

    # 申請（META）に結果を書く。状態（status）はワークフローが変える
    table.update_item(
        Key={"pk": f"CLAIM#{claim_id}", "sk": "META"},
        UpdateExpression="SET fieldsJson = :f, confidenceJson = :c, issuesJson = :i, decision = :d, "
                         "sha256 = :h, extractSource = :src, updatedAt = :now",
        ExpressionAttributeValues={
            ":f": json.dumps(fields, ensure_ascii=False), ":c": json.dumps(conf, ensure_ascii=False),
            ":i": json.dumps(issues, ensure_ascii=False), ":d": decision, ":h": sha256, ":src": source,
            ":now": now_iso(),
        },
    )
    # 明細（LINE#01, LINE#02, ...）
    with table.batch_writer() as batch:
        for i, it in enumerate(fields["items"], start=1):
            batch.put_item(Item={"pk": f"CLAIM#{claim_id}", "sk": f"LINE#{i:02d}", **{k: v for k, v in it.items() if v is not None}})
    audit(claim_id, "EXTRACTED", {"source": source, "fields": fields, "confidence": conf["values"],
                                  "ocr": {k: ocr.get(k) for k in ("lines", "avgConfidence", "elapsedMs", "error")},
                                  "llm": {k: llm.get(k) for k in ("inputTokens", "outputTokens", "elapsedMs", "error")}})
    audit(claim_id, "VALIDATED", {"decision": decision, "issues": issues})
    print(json.dumps({"claimId": claim_id, "decision": decision, "issues": [i["code"] for i in issues]}, ensure_ascii=False))

    total = fields.get("total")
    summary = f"{fields.get('vendor') or '（発行者不明）'} / {fields.get('date') or '（日付不明）'} / " + \
              (f"{total:,} 円" if isinstance(total, int) else "（金額不明）")
    return {"decision": decision, "issueCount": len(issues), "summary": summary,
            "reasons": rules.reasons_text(issues), "source": source}
