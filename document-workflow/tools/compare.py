"""2 つの方式（A: Textract + ルール / B: Bedrock）の読み取りを、サンプルの「正解」と比べる（07 章）。

    python compare.py
    python compare.py --textract-per-page 0.0 --input-per-mtok 0.0 --output-per-mtok 0.0   # 料金を入れて費用を見積もる

- samples/answers.json の正解と、S3 に残っている読み取り結果（extracted/）を突き合わせます。
- 料金の単価は変わるので、このスクリプトには書いていません。公式の料金ページを見て、自分で指定してください（米ドル）。
"""
import argparse
import json
import sys
from pathlib import Path

import boto3

import stack_outputs

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "lambda" / "common" / "python"))
from doc_fields import compact  # noqa: E402
from expense_rules import normalize_fields  # noqa: E402

SAMPLES = Path(__file__).resolve().parent / "samples"
FIELDS = ["doc_type", "vendor", "date", "total", "tax", "registration_number", "items"]


def same(key: str, got, want) -> bool:
    if key == "items":
        return len(got or []) == want
    if key == "vendor":
        g, w = compact(got), compact(want)
        return bool(g and w) and (g in w or w in g)
    return got == want


def read_json(s3, bucket, key):
    try:
        return json.loads(s3.get_object(Bucket=bucket, Key=key)["Body"].read())
    except s3.exceptions.NoSuchKey:
        return None


def main():
    parser = argparse.ArgumentParser(description="2 つの方式を正解と比べる")
    parser.add_argument("--textract-per-page", type=float, default=None, help="AnalyzeDocument（TABLES + LAYOUT）の 1 ページの料金")
    parser.add_argument("--input-per-mtok", type=float, default=None, help="モデルの入力 100 万トークンの料金")
    parser.add_argument("--output-per-mtok", type=float, default=None, help="モデルの出力 100 万トークンの料金")
    args = parser.parse_args()

    answers = {a["file"]: a for a in json.loads((SAMPLES / "answers.json").read_text(encoding="utf-8"))}
    s3 = boto3.client("s3", region_name=stack_outputs.REGION)
    table = boto3.resource("dynamodb", region_name=stack_outputs.REGION).Table(stack_outputs.get("TableName"))
    bucket = stack_outputs.get("BucketName")

    # 学習用: 件数が少ないので Scan で META を集める（同じファイルが何回もあれば、新しいものを使う）
    metas = {}
    for it in table.scan()["Items"]:
        if it.get("sk") == "META" and it.get("fileName") in answers:
            if it["fileName"] not in metas or it["createdAt"] > metas[it["fileName"]]["createdAt"]:
                metas[it["fileName"]] = it
    if not metas:
        sys.exit("比べる申請がありません。05 章の python scenarios.py を先に実行してください。")

    score = {"A": {k: 0 for k in FIELDS}, "B": {k: 0 for k in FIELDS}}
    time_ms = {"A": [], "B": []}
    pages, tin, tout, n = 0, 0, 0, 0
    print(f"{'ファイル':32} {'方式':4} " + " ".join(f"{k[:8]:>8}" for k in FIELDS) + "   時間(ms)")
    for fname, meta in sorted(metas.items()):
        cid = meta["claimId"]
        want = answers[fname]["answer"]
        tex = read_json(s3, bucket, f"extracted/{cid}/textract.json")
        bed = read_json(s3, bucket, f"extracted/{cid}/bedrock.json")
        if not tex or not bed:
            print(f"{fname:32} （どちらかの結果がありません。スキップ）")
            continue
        n += 1
        for name, res in (("A", tex), ("B", bed)):
            got = normalize_fields(res["fields"])
            marks = []
            for k in FIELDS:
                ok = same(k, got.get(k), want.get(k))
                score[name][k] += ok
                marks.append("○" if ok else "×")
            time_ms[name].append(res["elapsedMs"])
            print(f"{fname if name == 'A' else '':32} {name:4} " + " ".join(f"{m:>8}" for m in marks) + f"   {res['elapsedMs']:>7}")
        pages += tex.get("pages", 1)
        tin += bed["usage"]["inputTokens"]
        tout += bed["usage"]["outputTokens"]

    if not n:
        return
    print("\n正解した数（全 %d 件）" % n)
    for name, label in (("A", "A: Textract + ルール"), ("B", "B: Bedrock")):
        total = sum(score[name].values())
        avg = sum(time_ms[name]) / len(time_ms[name])
        print(f"  {label:22} " + "  ".join(f"{k}={score[name][k]}" for k in FIELDS) +
              f"  合計 {total}/{n * len(FIELDS)}  平均 {avg:,.0f} ms")

    print(f"\n使った量: Textract {pages} ページ / Bedrock 入力 {tin:,} トークン・出力 {tout:,} トークン")
    if None not in (args.textract_per_page, args.input_per_mtok, args.output_per_mtok):
        a = pages * args.textract_per_page
        b = tin / 1e6 * args.input_per_mtok + tout / 1e6 * args.output_per_mtok
        print(f"見積もり（指定した単価で）: A ≒ {a:.4f} USD（1 件 {a / n:.5f}） / B ≒ {b:.4f} USD（1 件 {b / n:.5f}）")
    else:
        print("費用を見積もるには、公式の料金ページの単価を --textract-per-page などで指定してください。")


if __name__ == "__main__":
    main()
