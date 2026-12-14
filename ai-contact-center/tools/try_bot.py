"""05 章：Connect を通さずに、Lex のボット（エイリアス live）と文字で話す。

    python try_bot.py                       # 対話モード（空の行で終わる）
    python try_bot.py --say 予約の確認 1001  # 1 行ずつ順番に送る
"""
import argparse
import uuid

from stack_outputs import outputs, session


def show(res):
    for m in res.get("messages", []):
        print(f"  ボット：{m.get('content')}")
    state = res.get("sessionState", {})
    intent = state.get("intent", {})
    slots = {k: (v or {}).get("value", {}).get("interpretedValue") for k, v in (intent.get("slots") or {}).items()}
    print(f"  └ インテント={intent.get('name')} 状態={intent.get('state')} 確認={intent.get('confirmationState')} "
          f"次の動き={state.get('dialogAction', {}).get('type')} スロット={slots}")
    attrs = state.get("sessionAttributes") or {}
    if attrs:
        print(f"  └ セッション属性={attrs}")


def main():
    p = argparse.ArgumentParser(description="Lex のボットと文字で話す")
    p.add_argument("--say", nargs="*", help="送る文（複数可）")
    args = p.parse_args()

    out = outputs()
    lex = session().client("lexv2-runtime")
    session_id = f"try-{uuid.uuid4().hex[:12]}"  # 会話ごとに新しい ID（同じ ID なら続きになる）
    print(f"ボット {out['BotId']} / エイリアス {out['BotAliasId']} / ja_JP / セッション {session_id}")

    first = [True]

    def send(text):
        print(f"あなた：{text}")
        kwargs = dict(botId=out["BotId"], botAliasId=out["BotAliasId"], localeId="ja_JP", sessionId=session_id, text=text)
        if first[0]:  # 最初の 1 回だけ、Connect の代わりにセッション属性を渡す（毎回渡すと上書きになる）
            kwargs["sessionState"] = {"sessionAttributes": {"channel": "TRY_BOT"}}
            first[0] = False
        show(lex.recognize_text(**kwargs))

    if args.say:
        for text in args.say:
            send(text)
        return
    print("話しかけてください（空の行で終わります）。例：予約の確認 → 1001")
    while True:
        text = input("> ").strip()
        if not text:
            break
        send(text)


if __name__ == "__main__":
    main()
