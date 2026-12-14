"""管理者として「確認待ち」の画像を承認 / 却下する（06 章。Human-in-the-loop）。

    python review.py list                         # 確認待ちの一覧（サムネイルの URL 付き）
    python review.py approve <imageId>            # 承認 → 公開
    python review.py reject <imageId> --comment "文字に電話番号が写っている"

ワークフローは WaitForReview の状態で止まっていて、DynamoDB に「タスクトークン」を保存している。
このスクリプトは、そのトークンを付けて Step Functions の SendTaskSuccess を呼び、ワークフローを先に進める。
（AWS の認証情報 = 自分の IAM の権限で呼ぶので、認証なしの API よりも安全）
"""
import argparse
import json

import boto3
from boto3.dynamodb.conditions import Attr

import stack_outputs

REGION = stack_outputs.REGION


def table():
    return boto3.resource("dynamodb", region_name=REGION).Table(stack_outputs.get("TableName"))


def list_pending() -> None:
    # 学習用に Scan で探す（データが少ないので十分）。本番では「確認待ち」だけの GSI（スパースインデックス）を作る
    t = table()
    items, kwargs = [], {"FilterExpression": Attr("status").eq("PENDING_REVIEW")}
    while True:
        res = t.scan(**kwargs)
        items += res.get("Items", [])
        if "LastEvaluatedKey" not in res:
            break
        kwargs["ExclusiveStartKey"] = res["LastEvaluatedKey"]
    if not items:
        print("確認待ちの画像はありません。")
        return
    s3 = boto3.client("s3", region_name=REGION)
    bucket = stack_outputs.get("BucketName")
    for it in sorted(items, key=lambda x: x.get("createdAt", "")):
        ready = "待機中（承認できます）" if it.get("reviewToken") else "トークンの保存前（数秒待って再実行）"
        print(f"- {it['imageId']}  「{it.get('title')}」 by {it.get('owner')}  [{ready}]")
        print(f"    理由: {it.get('reason')}")
        print(f"    ラベル: {', '.join(json.loads(it.get('labelsJson') or '[]'))}")
        if it.get("thumbKey"):
            url = s3.generate_presigned_url("get_object", Params={"Bucket": bucket, "Key": it["thumbKey"]}, ExpiresIn=600)
            print(f"    サムネイル（10 分有効）: {url}")


def decide(image_id: str, decision: str, comment: str, reviewer: str) -> None:
    item = table().get_item(Key={"pk": f"IMG#{image_id}", "sk": "META"}).get("Item")
    if not item:
        raise SystemExit(f"画像 {image_id} が見つかりません。")
    if item.get("status") != "PENDING_REVIEW" or not item.get("reviewToken"):
        raise SystemExit(f"画像 {image_id} は確認待ちではありません（status={item.get('status')}）。")

    sfn = boto3.client("stepfunctions", region_name=REGION)
    output = {"decision": decision, "reviewer": reviewer, "comment": comment}
    try:
        # このタスクトークンを持っている人だけが、止まっている状態を先に進められる
        sfn.send_task_success(taskToken=item["reviewToken"], output=json.dumps(output, ensure_ascii=False))
    except sfn.exceptions.TaskTimedOut:
        raise SystemExit("時間切れです（確認待ちのタイムアウトを過ぎたか、実行が終わっています）。")
    except sfn.exceptions.InvalidToken:
        raise SystemExit("トークンが正しくありません。")
    print(f"{image_id} を {decision} しました: {json.dumps(output, ensure_ascii=False)}")
    print("状態は、画面か次のコマンドで確認できます:")
    print(f"  python status.py {image_id}")


def main() -> None:
    parser = argparse.ArgumentParser(description="確認待ちの画像を承認 / 却下する")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="確認待ちの一覧")
    for name in ("approve", "reject"):
        p = sub.add_parser(name)
        p.add_argument("image_id")
        p.add_argument("--comment", default="")
        p.add_argument("--reviewer", default="admin")
    args = parser.parse_args()
    if args.cmd == "list":
        list_pending()
    else:
        decide(args.image_id, args.cmd, args.comment, args.reviewer)


if __name__ == "__main__":
    main()
