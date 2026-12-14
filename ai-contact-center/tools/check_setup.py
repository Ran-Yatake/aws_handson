"""02 章：この教材で使うサービスを、自分の認証情報で呼べるかを確かめる（何も作らない）。"""
import sys

from botocore.exceptions import ClientError, NoCredentialsError

from stack_outputs import REGION, session


def check(label, fn):
    try:
        detail = fn()
        print(f"[OK] {label}{'：' + detail if detail else ''}")
        return True
    except NoCredentialsError:
        print(f"[NG] {label}：認証情報がありません（02 章 3 節）")
    except ClientError as e:
        print(f"[NG] {label}：{e.response['Error']['Code']} {e.response['Error'].get('Message', '')}")
    except Exception as e:  # 接続のエラーなど
        print(f"[NG] {label}：{e}")
    return False


def main():
    s = session()
    print(f"リージョン：{REGION}")
    if REGION != "ap-northeast-1":
        print("  ※ この教材は東京リージョン（ap-northeast-1）を想定しています。")
    results = [
        check("① 認証情報（STS）", lambda: "アカウントを確認しました（ID は表示しません）" if s.client("sts").get_caller_identity()["Account"] else ""),
        check("② Amazon Connect", lambda: f"いまあるインスタンス {len(s.client('connect').list_instances(MaxResults=10).get('InstanceSummaryList', []))} 個"),
        check("③ Amazon Lex V2", lambda: f"いまあるボット {len(s.client('lexv2-models').list_bots(maxResults=10).get('botSummaries', []))} 個"),
        check(
            "④ Amazon Polly の日本語の声",
            lambda: "、".join(
                f"{v['Id']}({'/'.join(v.get('SupportedEngines', []))})"
                for v in s.client("polly").describe_voices(LanguageCode="ja-JP")["Voices"]
            ),
        ),
        check("⑤ DynamoDB", lambda: f"テーブル {len(s.client('dynamodb').list_tables(Limit=10).get('TableNames', []))} 個（最大 10 個まで表示）"),
    ]
    if all(results):
        print("\nすべて OK です。03 章に進みましょう。")
    else:
        sys.exit("\nNG があります。09 章のトラブルシューティングを見るか、講師に相談してください。")


if __name__ == "__main__":
    main()
