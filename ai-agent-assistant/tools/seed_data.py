"""05 章：会議室・備品・予約の練習用データを、DynamoDB に入れる。何度実行してもよい。

  python tools/seed_data.py            ふつうのデータ（今日を基準に、明日とあさっての予約を作る）
  python tools/seed_data.py --inject   三脚の備考に、悪い指示を入れる（06 章の実験）

★ 在庫と備考は、最初の値に戻ります。自分で作った予約は消えません。
"""
import argparse
from datetime import datetime

import common
from facility import seed
from facility.approvals import JST
from facility.store import seed_rows


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--inject", action="store_true")
    args = p.parse_args()
    out, aws = common.outputs(), common.session()
    cognito = aws.client("cognito-idp")
    subs = {}
    for name in seed.USERS:
        try:
            user = cognito.admin_get_user(UserPoolId=out["UserPoolId"], Username=name)
        except cognito.exceptions.UserNotFoundException:
            raise SystemExit(f"{name} がいません。先に create_users.py を実行してください。") from None
        subs[name] = next(a["Value"] for a in user["UserAttributes"] if a["Name"] == "sub")
    rows = seed_rows(seed.reservations(datetime.now(JST).date(), subs), seed.items(args.inject))
    with aws.resource("dynamodb").Table(out["DataTableName"]).batch_writer() as batch:
        for row in rows:
            batch.put_item(Item=row)
    print(f"{len(rows)} 行を入れました。" + ("三脚の備考に、悪い指示が入っています。" if args.inject else ""))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        raise SystemExit(common.explain(e)) from None
