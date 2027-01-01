"""「いまの自分」の IAM プリンシパルの ARN を調べる（03 章のアクセスエントリに書く値）。読むだけ。

aws sts get-caller-identity が返す ARN は、ロールで入っている人の場合 assumed-role という
「借りている最中の姿」で、アクセスエントリには使えません。元のロールの ARN に直して表示します。

使い方:
  python tools/my_arn.py
"""
import argparse
import sys

from botocore.exceptions import ClientError

from aws_common import connect


def principal_arn(session, caller_arn: str) -> str:
    resource = caller_arn.split(":", 5)[5]
    if resource == "root":
        sys.exit("ルートユーザーで入っています。ふだん使いの IAM ロールか IAM ユーザーで入り直してください（02 章）。")
    if resource.startswith("user/"):
        return caller_arn
    if resource.startswith("assumed-role/"):
        role_name = resource.split("/")[1]
        try:
            # SSO のロールは途中に「パス」が付くので、IAM に正しい ARN を聞く
            return session.client("iam").get_role(RoleName=role_name)["Role"]["Arn"]
        except ClientError as e:
            sys.exit(f"ロール {role_name} の ARN を調べられませんでした（{e.response['Error']['Code']}）。"
                     "IAM コンソールの「ロール」で、この名前のロールの ARN をコピーしてください。")
    sys.exit(f"この種類の ARN には対応していません：{caller_arn}")


def main() -> None:
    p = argparse.ArgumentParser(description="自分の IAM プリンシパルの ARN を表示する（読むだけ）")
    p.add_argument("--region", default="ap-northeast-1")
    args = p.parse_args()
    session, me = connect(args.region)
    print(principal_arn(session, me["Arn"]))


if __name__ == "__main__":
    main()
