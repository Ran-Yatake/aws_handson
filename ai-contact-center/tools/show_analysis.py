"""07 章：Contact Lens（会話の分析）の結果ファイルを S3 から読み、文字起こし・感情・カテゴリを表示する。

    python show_analysis.py              # 結果ファイルの一覧（新しい順）
    python show_analysis.py --id <問い合わせ ID>   # 1 件の分析結果
"""
import argparse
import json

from stack_outputs import outputs, session

SENTIMENT_JA = {"POSITIVE": "肯定的", "NEGATIVE": "否定的", "NEUTRAL": "中立", "MIXED": "混在"}


def list_analysis(s3, bucket):
    items = []
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket):
        for obj in page.get("Contents", []):
            if "Analysis/" in obj["Key"] and obj["Key"].endswith(".json"):
                items.append(obj)
    return sorted(items, key=lambda o: o["LastModified"], reverse=True)


def show(doc):
    print(f"チャネル：{doc.get('Channel')}  言語：{doc.get('LanguageCode')}  問い合わせ ID：{(doc.get('CustomerMetadata') or {}).get('ContactId')}")
    chars = doc.get("ConversationCharacteristics") or {}
    overall = ((chars.get("Sentiment") or {}).get("OverallSentiment")) or {}
    if overall:
        print("全体の感情スコア（-5〜+5）：" + "、".join(f"{k}={v}" for k, v in overall.items()))
    if chars.get("TotalConversationDurationMillis"):
        print(f"会話の長さ：{chars['TotalConversationDurationMillis'] / 1000:.0f} 秒")
    matched = ((doc.get("Categories") or {}).get("MatchedCategories")) or []
    print(f"当てはまったカテゴリ（ルール）：{', '.join(matched) if matched else '（なし）'}")
    print("\n--- 文字起こし ---")
    for t in doc.get("Transcript") or []:
        who = t.get("ParticipantRole") or t.get("ParticipantId")
        senti = SENTIMENT_JA.get(t.get("Sentiment", ""), t.get("Sentiment", ""))
        print(f"[{who}]{'（' + senti + '）' if senti else ''} {t.get('Content')}")
    summary = (doc.get("ConversationCharacteristics") or {}).get("ContactSummary") or doc.get("ContactSummary")
    if summary:
        print("\n--- 要約 ---")
        print(json.dumps(summary, ensure_ascii=False, indent=2))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--id", help="問い合わせ ID")
    args = p.parse_args()
    bucket = outputs()["DataBucketName"]
    s3 = session().client("s3")
    items = list_analysis(s3, bucket)
    if args.id:
        items = [o for o in items if args.id in o["Key"]]
        if not items:
            print("分析結果がまだありません。通話・チャットが終わってから数分待ってください（07 章）。")
            return
        doc = json.loads(s3.get_object(Bucket=bucket, Key=items[0]["Key"])["Body"].read())
        show(doc)
        return
    if not items:
        print("分析結果がまだありません。")
        return
    for o in items[:20]:
        print(f"{o['LastModified']:%Y-%m-%d %H:%M}  {o['Key']}")
    print("\n--id <問い合わせ ID>（キーの中の英数字とハイフンの部分）で中身を表示します。")


if __name__ == "__main__":
    main()
