"""Cognito の「確認後（Post confirmation）」トリガー。

サインアップしたユーザーがメールの確認コードを入力し終えたときに 1 回だけ呼ばれる。
ユーザーのプロフィール（sub とメールアドレス）を DynamoDB に書き、
ボードへの招待（メールアドレスでの検索）に使えるようにする。
"""
import os
from datetime import datetime, timezone

import boto3

TABLE = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])


def handler(event, context):
    # パスワードを忘れたときの確認（ConfirmForgotPassword）でも呼ばれるので、サインアップのときだけ書く
    if event.get("triggerSource") != "PostConfirmation_ConfirmSignUp":
        return event

    attrs = event["request"]["userAttributes"]
    sub = attrs["sub"]
    email = attrs.get("email", "").strip().lower()
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")

    TABLE.put_item(
        Item={
            "PK": f"USER#{sub}",
            "SK": "PROFILE",
            "type": "profile",
            "userId": sub,
            "email": email,
            "displayName": email.split("@")[0],  # 画面に出す名前（メールの @ より前）
            "createdAt": now,
            # GSI1: メールアドレスからユーザーを探す（招待のとき）
            "GSI1PK": f"EMAIL#{email}",
            "GSI1SK": "PROFILE",
        }
    )
    print(f"profile created: sub={sub}")  # メールアドレスはログに出さない
    # Cognito のトリガーは、受け取った event をそのまま返す決まり
    return event
