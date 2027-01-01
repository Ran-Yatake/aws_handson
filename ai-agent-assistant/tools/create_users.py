"""05 章：練習用の利用者を 3 人作る。パスワードは自分で決めて入力する（画面にもファイルにも残らない）。

  python tools/create_users.py
"""
import getpass

import common
from facility import seed


def main() -> None:
    pool = common.outputs()["UserPoolId"]
    cognito = common.session().client("cognito-idp")
    password = getpass.getpass("3 人に共通のパスワード（12 文字以上、英大文字・英小文字・数字を含む）: ")
    if password != getpass.getpass("もう一度: "):
        raise SystemExit("2 つのパスワードが違います。")
    for name, groups in seed.USERS.items():
        try:
            cognito.admin_create_user(UserPoolId=pool, Username=name, MessageAction="SUPPRESS")
        except cognito.exceptions.UsernameExistsException:
            pass  # もうあるときは、パスワードとグループだけを直す
        cognito.admin_set_user_password(UserPoolId=pool, Username=name, Password=password, Permanent=True)
        for g in groups:
            cognito.admin_add_user_to_group(UserPoolId=pool, Username=name, GroupName=g)
        print(f"{name} を用意しました（グループ: {'、'.join(groups) or 'なし'}）")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        raise SystemExit(common.explain(e)) from None
