"""06 章：オペレーター（Connect のユーザー）を 1 人作る。

    python create_agent.py --username agent01 --first まめ子 --last 星野

パスワードは画面に表示されない入力欄で聞きます（ファイルやコマンドの履歴に残さないため）。
"""
import argparse
import getpass
import re
import sys

from botocore.exceptions import ClientError

from stack_outputs import outputs, session


def valid_password(pw):
    # Connect のパスワードの条件：8〜64 文字、英大文字・英小文字・数字をそれぞれ 1 つ以上
    return 8 <= len(pw) <= 64 and re.search(r"[A-Z]", pw) and re.search(r"[a-z]", pw) and re.search(r"[0-9]", pw)


def main():
    p = argparse.ArgumentParser(description="オペレーターを作る")
    p.add_argument("--username", default="agent01")
    p.add_argument("--first", default="まめ子", help="名（画面に表示される）")
    p.add_argument("--last", default="星野", help="姓")
    args = p.parse_args()

    out = outputs()
    connect = session().client("connect")
    instance_id = out["InstanceId"]

    # 最初からある「Agent」のセキュリティプロファイル（CCP を使える権限）を探す
    profiles = connect.list_security_profiles(InstanceId=instance_id)["SecurityProfileSummaryList"]
    agent_profile = next((x for x in profiles if x["Name"] == "Agent"), None)
    if not agent_profile:
        sys.exit("セキュリティプロファイル「Agent」が見つかりません。")

    pw = getpass.getpass("パスワード（8 文字以上・英大文字・英小文字・数字を含む）：")
    if not valid_password(pw):
        sys.exit("パスワードの条件を満たしていません。")
    if pw != getpass.getpass("もう一度：") :
        sys.exit("パスワードが一致しません。")

    try:
        res = connect.create_user(
            InstanceId=instance_id,
            Username=args.username,
            Password=pw,
            IdentityInfo={"FirstName": args.first, "LastName": args.last},
            PhoneConfig={"PhoneType": "SOFT_PHONE", "AutoAccept": False, "AfterContactWorkTimeLimit": 30},
            SecurityProfileIds=[agent_profile["Id"]],
            RoutingProfileId=out["RoutingProfileArn"].split("/")[-1],
        )
    except ClientError as e:
        sys.exit(f"作れませんでした：{e.response['Error']['Code']} {e.response['Error'].get('Message', '')}")
    print(f"オペレーター {args.username}（{args.last} {args.first}）を作りました。UserId={res['UserId']}")
    print(f"CCP：{out['CcpUrl']} を開き、このユーザー名とパスワードでログインしてください。")


if __name__ == "__main__":
    main()
