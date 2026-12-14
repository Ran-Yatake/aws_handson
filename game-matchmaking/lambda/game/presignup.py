"""Cognito の「サインアップ前」トリガー: 確認コードなしで登録を完了させる（学習用の簡易登録）"""

import re

# プレイヤー名に使える文字（英小文字・数字・ハイフン・アンダースコア、3〜20 文字）
NAME_PATTERN = re.compile(r"^[a-z0-9_-]{3,20}$")


def handler(event, context):
    username = event.get("userName", "")
    if not NAME_PATTERN.match(username):
        # 例外を投げると、サインアップは失敗する（メッセージはクライアントに返る）
        raise Exception("プレイヤー名は英小文字・数字・- _ の 3〜20 文字にしてください")

    # メールや電話での確認をせずに、登録を完了させる
    event["response"]["autoConfirmUser"] = True
    return event
