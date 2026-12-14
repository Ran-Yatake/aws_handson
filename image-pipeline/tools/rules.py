"""判定ルール（しきい値・要確認ラベル）を見る・変える（06 章）。

ワークフローは、実行のたびに DynamoDB の CONFIG / moderation を読む（LoadRules の状態）。
ここを変えると、デプロイし直さなくても判定が変わる。項目がなければ cdk.json の既定値を使う。

    python rules.py show
    python rules.py set --review-threshold 0              # 0 以上 = すべての画像が確認待ちになる（しきい値の実験）
    python rules.py set --review-labels Text,Mountain     # 「山」が写っていたら確認待ち（実験用）
    python rules.py reset                                 # 項目を消して既定値に戻す
"""
import argparse
from decimal import Decimal

import boto3

import stack_outputs

KEY = {"pk": "CONFIG", "sk": "moderation"}


def table():
    return boto3.resource("dynamodb", region_name=stack_outputs.REGION).Table(stack_outputs.get("TableName"))


def show() -> None:
    item = table().get_item(Key=KEY).get("Item")
    if not item:
        print("CONFIG / moderation はありません → cdk.json の既定値で判定します。")
        print("（既定値: defaultReviewThreshold / defaultRejectThreshold / defaultReviewLabels）")
        return
    print(f"reviewThreshold = {item.get('reviewThreshold', '(既定値)')}   この確信度以上の不適切ラベル → 人の確認")
    print(f"rejectThreshold = {item.get('rejectThreshold', '(既定値)')}   この確信度以上の不適切ラベル → 自動で非公開")
    print(f"reviewLabels    = {sorted(item.get('reviewLabels', [])) or '(既定値)'}   このラベルが付いたら → 人の確認")


def set_rules(review_threshold: float | None, reject_threshold: float | None, review_labels: str | None) -> None:
    item = table().get_item(Key=KEY).get("Item") or dict(KEY)
    if review_threshold is not None:
        item["reviewThreshold"] = Decimal(str(review_threshold))
    if reject_threshold is not None:
        item["rejectThreshold"] = Decimal(str(reject_threshold))
    if review_labels is not None:
        labels = {s.strip() for s in review_labels.split(",") if s.strip()}
        if labels:
            item["reviewLabels"] = labels  # 文字列セット（SS）として保存される
        else:
            item.pop("reviewLabels", None)  # 空のセットは保存できないので、項目から外す（= 既定値）
    table().put_item(Item=item)
    show()


def main() -> None:
    parser = argparse.ArgumentParser(description="判定ルール")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("show")
    p = sub.add_parser("set")
    p.add_argument("--review-threshold", type=float)
    p.add_argument("--reject-threshold", type=float)
    p.add_argument("--review-labels", help="カンマ区切り（例: Text,Poster）")
    sub.add_parser("reset")
    args = parser.parse_args()
    if args.cmd == "show":
        show()
    elif args.cmd == "set":
        set_rules(args.review_threshold, args.reject_threshold, args.review_labels)
    else:
        table().delete_item(Key=KEY)
        print("CONFIG / moderation を消しました（cdk.json の既定値に戻ります）。")


if __name__ == "__main__":
    main()
