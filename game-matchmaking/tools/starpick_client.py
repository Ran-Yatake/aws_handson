"""スターピックのゲームサーバーにつないで、1 試合を遊ぶ部分（人間もボットもこれを使う）"""

import json
import socket


def card_text(card):
    return f"★{card['v']}" if card.get("star") else str(card["v"])


def points(card):
    return card["v"] * 2 if card.get("star") else card["v"]


def play_game(host, port, player_id, player_session_id, chooser, show=print):
    """サーバーに接続し、試合が終わるまで進める。最後の end メッセージを返す。

    chooser(state) は "L" か "R" を返す関数（人間なら入力、ボットなら自動で決める）
    """
    sock = socket.create_connection((host, int(port)), timeout=10)
    sock.settimeout(None)  # 相手を待つ時間があるので、接続後は時間切れにしない
    f = sock.makefile("rwb")

    def send(msg):
        f.write((json.dumps(msg) + "\n").encode("utf-8"))
        f.flush()

    send({"type": "join", "playerId": player_id, "playerSessionId": player_session_id})
    try:
        for raw in f:
            msg = json.loads(raw.decode("utf-8"))
            kind = msg.get("type")
            if kind == "wait":
                show(f"… {msg['message']}")
            elif kind == "start":
                show(f"▶ 試合開始: {' vs '.join(msg['players'])}（先手: {msg['first']}）")
            elif kind == "state":
                if msg["turn"] == player_id:
                    send({"type": "pick", "side": chooser(msg)})
            elif kind == "picked":
                p = msg["pick"]
                auto = "（時間切れ）" if p.get("auto") else ""
                show(f"  {p['player']} が {p['side']} から {card_text(p['card'])} を取った +{p['points']}{auto}  {msg['scores']}")
            elif kind == "error":
                show(f"！ {msg['message']}")
            elif kind == "end":
                return msg
    finally:
        sock.close()
    return None


def show_board(state):
    """人間用: いまの場の様子を表示する"""
    cards = state["cards"]
    row = "  ".join(card_text(c) for c in cards)
    scores = "   ".join(f"{name}: {score} 点" for name, score in state["scores"].items())
    print()
    print(f"  [L]  {row}  [R]")
    print(f"  {scores}")
    print(f"  左はし L = {points(cards[0])} 点 ／ 右はし R = {points(cards[-1])} 点（持ち時間 {state['timeLimitSec']} 秒）")


def human_chooser(player_id):
    def choose(state):
        show_board(state)
        while True:
            side = input("  あなたの番です。L か R を入力 > ").strip().upper()
            if side in ("L", "R"):
                return side
            print("  L か R を入力してください")

    return choose
