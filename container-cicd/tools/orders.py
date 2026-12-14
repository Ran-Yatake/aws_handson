"""Aurora の注文のテーブルを、RDS Data API で読む（VPC の外の自分の PC から、IAM の権限で SQL を実行できる）。

    python orders.py              # 新しい注文 10 件
    python orders.py versions     # どのバージョンが何件の注文を受けたか（06 章）
    python orders.py sql "SELECT COUNT(*) FROM orders"   # 好きな SELECT を実行する

※ Aurora が一時停止しているときは、再開するまで 15〜30 秒ほどかかります。
"""
import argparse
import time

import boto3

from stack_outputs import REGION, get

rds_data = boto3.client("rds-data", region_name=REGION)


def run(sql: str) -> tuple[list[str], list[list]]:
    for attempt in range(6):
        try:
            res = rds_data.execute_statement(
                resourceArn=get("DbClusterArn"),
                secretArn=get("DbSecretArn"),
                database="mogiten",
                sql=sql,
                includeResultMetadata=True,
            )
            break
        except rds_data.exceptions.DatabaseResumingException:
            print("Aurora が一時停止から再開しています。少し待ちます…")
            time.sleep(5 + attempt * 5)
        except rds_data.exceptions.BadRequestException as e:
            if 'relation "orders" does not exist' in str(e):
                raise SystemExit("まだ orders テーブルがありません。アプリの画面から 1 回注文してください（最初の注文でテーブルができます）。")
            raise
    else:
        raise SystemExit("Aurora が再開しませんでした。少し待ってから、もう一度実行してください。")
    columns = [c["name"] for c in res.get("columnMetadata", [])]
    rows = [[list(v.values())[0] if v and not v.get("isNull") else None for v in rec] for rec in res.get("records", [])]
    return columns, rows


def show(columns: list[str], rows: list[list]) -> None:
    if not columns:
        print("（結果なし）")
        return
    widths = [max(len(str(c)), *(len(str(r[i])) for r in rows)) if rows else len(str(c)) for i, c in enumerate(columns)]
    print("  ".join(str(c).ljust(w) for c, w in zip(columns, widths)))
    print("  ".join("-" * w for w in widths))
    for r in rows:
        print("  ".join(str(v).ljust(w) for v, w in zip(r, widths)))
    print(f"（{len(rows)} 行）")


def main() -> None:
    parser = argparse.ArgumentParser(description="注文のテーブルを読む（Data API）")
    parser.add_argument("mode", nargs="?", choices=["latest", "versions", "sql"], default="latest")
    parser.add_argument("query", nargs="?", help="sql モードで実行する SELECT 文")
    args = parser.parse_args()
    if args.mode == "versions":
        sql = "SELECT taken_by AS version, COUNT(*) AS orders, MIN(created_at) AS first, MAX(created_at) AS last FROM orders GROUP BY taken_by ORDER BY MIN(created_at)"
    elif args.mode == "sql":
        if not args.query or not args.query.strip().lower().startswith("select"):
            raise SystemExit("sql モードでは SELECT 文だけを実行できます（学習用の安全のため）")
        sql = args.query
    else:
        sql = "SELECT ticket_no, item_id, quantity, total_yen, status, taken_by, created_at FROM orders ORDER BY id DESC LIMIT 10"
    show(*run(sql))


if __name__ == "__main__":
    main()
