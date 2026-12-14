"""チャットのモデレーター（管理者）の操作（06 章）。自分の AWS の認証情報（IAM）で動きます。

    python chat_admin.py token                 # モデレーター用のチャットトークンを作る（web/moderator.html に貼る）
    python chat_admin.py recent --minutes 10   # 最近のメッセージ（チャットのログ）を、ID 付きで表示する
    python chat_admin.py delete <メッセージ ID> # メッセージを消す（全員の画面から消える）
    python chat_admin.py kick <ユーザー ID>    # その人をチャットから切断する
    python chat_admin.py ban <ユーザー ID>     # 切断し、1 日トークンを出さない（出入り禁止）
    python chat_admin.py unban <ユーザー ID>
    python chat_admin.py announce "お知らせ"   # 部屋に「お知らせ」のイベントを送る
    python chat_admin.py ngwords show          # 置き換える NG ワードを見る
    python chat_admin.py ngwords set ばか,あほ,へたくそ   # NG ワードを変える（Lambda の環境変数を書き換える）
"""
import argparse
import json
import secrets
import time

import boto3

from stack_outputs import REGION, get

ivschat = boto3.client("ivschat", region_name=REGION)
logs = boto3.client("logs", region_name=REGION)
lambda_client = boto3.client("lambda", region_name=REGION)


def token() -> None:
    user_id = f"moderator-{secrets.token_hex(3)}"
    # ★ モデレーターには、削除（DELETE_MESSAGE）と切断（DISCONNECT_USER）の権限も付ける
    result = ivschat.create_chat_token(
        roomIdentifier=get("RoomArn"),
        userId=user_id,
        capabilities=["SEND_MESSAGE", "DELETE_MESSAGE", "DISCONNECT_USER"],
        sessionDurationInMinutes=60,
        attributes={"displayName": "モデレーター", "role": "moderator"},
    )
    print(f"ユーザー ID          : {user_id}")
    print(f"トークンの有効期限   : {result['tokenExpirationTime']}（この時刻までに接続する）")
    print(f"接続できる時間の期限 : {result['sessionExpirationTime']}")
    print("\n▼ 次の 1 行を web/moderator.html の「トークン」に貼り付けて「接続」を押してください（人に見せない）")
    print(result["token"])


def recent(minutes: int) -> None:
    """チャットのログ（⑤ のロググループ）から、最近のメッセージを読む。ログに出るまで 10 秒ほどかかる。"""
    start = int((time.time() - minutes * 60) * 1000)
    events = logs.filter_log_events(logGroupName=get("ChatLogGroup"), startTime=start, limit=200).get("events", [])
    if not events:
        print(f"この {minutes} 分のログはありません（メッセージを送ってから 10 秒ほど待つ）。")
        return
    print(f"{'時刻':20} {'種類':8} {'メッセージ ID':16} {'ユーザー ID':24} 内容")
    for e in events:
        record = json.loads(e["message"])
        p = record.get("payload", {})
        sender = p.get("Sender", {})
        name = sender.get("Attributes", {}).get("displayName", "")
        content = p.get("Content") or f"[{p.get('EventName', '')}] {json.dumps(p.get('Attributes', {}), ensure_ascii=False)}"
        print(f"{record.get('event_timestamp', '')[:19]:20} {record.get('type', ''):8} {p.get('Id', ''):16} "
              f"{sender.get('UserId', ''):24} {name}: {content}")


def delete(message_id: str, reason: str) -> None:
    ivschat.delete_message(roomIdentifier=get("RoomArn"), id=message_id, reason=reason)
    print(f"削除しました: {message_id}（画面には aws:DELETE_MESSAGE のイベントが届く）")


def kick(user_id: str, reason: str) -> None:
    ivschat.disconnect_user(roomIdentifier=get("RoomArn"), userId=user_id, reason=reason)
    print(f"切断しました: {user_id}（新しいトークンを取れば、また入れます。止めるなら ban）")


def ban(user_id: str, hours: int, reason: str) -> None:
    table = boto3.resource("dynamodb", region_name=REGION).Table(get("TableName"))
    table.put_item(Item={"pk": "BAN", "sk": user_id, "reason": reason,
                         "expiresAt": int(time.time()) + hours * 3600})
    print(f"出入り禁止にしました: {user_id}（{hours} 時間。API がトークンを出さなくなる）")
    kick(user_id, reason)


def unban(user_id: str) -> None:
    table = boto3.resource("dynamodb", region_name=REGION).Table(get("TableName"))
    table.delete_item(Key={"pk": "BAN", "sk": user_id})
    print(f"出入り禁止を解きました: {user_id}")


def announce(text: str) -> None:
    # SendEvent: メッセージではなく「イベント」を部屋の全員に送る。レビューハンドラーは通らない
    ivschat.send_event(roomIdentifier=get("RoomArn"), eventName="announcement", attributes={"text": text[:200]})
    print(f"お知らせを送りました: {text}")


def ngwords(action: str, words: str | None) -> None:
    name = get("ReviewFunctionName")
    config = lambda_client.get_function_configuration(FunctionName=name)
    env = config.get("Environment", {}).get("Variables", {})
    if action == "show":
        print(f"NG ワード（{name}）: {env.get('NG_REPLACE_WORDS', '')}")
        return
    env["NG_REPLACE_WORDS"] = ",".join(w.strip() for w in (words or "").split(",") if w.strip())
    lambda_client.update_function_configuration(FunctionName=name, Environment={"Variables": env})
    print(f"NG ワードを変えました: {env['NG_REPLACE_WORDS']}")
    print("※ 次に cdk deploy すると cdk.json の ngReplaceWords に戻ります。ずっと使うなら cdk.json も直してください。")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="チャットのモデレーター操作")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("token", help="モデレーター用のトークンを作る")
    p_recent = sub.add_parser("recent", help="最近のメッセージを見る")
    p_recent.add_argument("--minutes", type=int, default=10)
    p_delete = sub.add_parser("delete", help="メッセージを消す")
    p_delete.add_argument("message_id")
    p_delete.add_argument("--reason", default="モデレーターが削除しました")
    p_kick = sub.add_parser("kick", help="切断する")
    p_kick.add_argument("user_id")
    p_kick.add_argument("--reason", default="モデレーターが切断しました")
    p_ban = sub.add_parser("ban", help="出入り禁止にする")
    p_ban.add_argument("user_id")
    p_ban.add_argument("--hours", type=int, default=24)
    p_ban.add_argument("--reason", default="出入り禁止になりました")
    p_unban = sub.add_parser("unban", help="出入り禁止を解く")
    p_unban.add_argument("user_id")
    p_announce = sub.add_parser("announce", help="お知らせを送る")
    p_announce.add_argument("text")
    p_ng = sub.add_parser("ngwords", help="NG ワードを見る・変える")
    p_ng.add_argument("action", choices=["show", "set"])
    p_ng.add_argument("words", nargs="?")
    args = parser.parse_args()

    if args.command == "token":
        token()
    elif args.command == "recent":
        recent(args.minutes)
    elif args.command == "delete":
        delete(args.message_id, args.reason)
    elif args.command == "kick":
        kick(args.user_id, args.reason)
    elif args.command == "ban":
        ban(args.user_id, args.hours, args.reason)
    elif args.command == "unban":
        unban(args.user_id)
    elif args.command == "announce":
        announce(args.text)
    else:
        ngwords(args.action, args.words)
