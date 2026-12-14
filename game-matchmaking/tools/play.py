"""スターピックをターミナルで遊ぶクライアント

使い方:
  python play.py signup alice              プレイヤー alice を登録する（パスワードは自動で作って保存）
  python play.py match alice               マッチングして対戦する
  python play.py me alice                  自分の成績・順位を見る
  python play.py leaderboard [--board daily]   ランキングを見る（サインイン不要）
  python play.py connect alice --server 127.0.0.1:7001 [--psid psess-...]
                                           マッチングを使わずに、サーバーへ直接つなぐ（04 章）
"""

import argparse
import json

import game_api
from starpick_client import human_chooser, play_game

STATUS_TEXT = {
    "QUEUED": "受付済み",
    "SEARCHING": "相手を探しています",
    "PLACING": "相手が決まりました。ゲームサーバーを準備しています",
    "COMPLETED": "マッチング成立！",
    "TIMED_OUT": "時間内に相手が見つかりませんでした",
    "CANCELLED": "取り消されました",
    "FAILED": "失敗しました",
}


def show_end(end, me):
    if end is None:
        print("サーバーとの接続が切れました")
        return
    winner = end.get("winner")
    verdict = "引き分け" if winner is None else ("あなたの勝ち！" if winner == me else "あなたの負け…")
    print(f"■ 試合終了: {end['scores']}  → {verdict}（理由: {end['reason']}）")


def cmd_signup(args):
    game_api.signup(args.name)
    print(f"プレイヤー {args.name} を登録しました（パスワードは tools/.players/{args.name}.json に保存）")


def cmd_match(args):
    def on_update(status, ticket, elapsed):
        print(f"[{elapsed:5.1f} 秒] {status:10s} {STATUS_TEXT.get(status, '')}")

    ticket = game_api.wait_for_match(args.name, on_update)
    if ticket["status"] != "COMPLETED":
        print(json.dumps(ticket, ensure_ascii=False, indent=2))
        return
    host, port = ticket["ipAddress"], ticket["port"]
    print(f"相手: {', '.join(ticket.get('opponents', []))}  接続先: {host}:{port}")
    end = play_game(host, port, args.name, ticket["playerSessionId"], human_chooser(args.name))
    show_end(end, args.name)


def cmd_connect(args):
    host, port = args.server.rsplit(":", 1)
    end = play_game(host, port, args.name, args.psid, human_chooser(args.name))
    show_end(end, args.name)


def cmd_me(args):
    res = game_api.call("GET", "/me", game_api.id_token(args.name))
    p = res["player"]
    print(f"■ {p['playerId']}  レーティング {p['rating']}  {p.get('wins', 0)} 勝 {p.get('losses', 0)} 敗 {p.get('draws', 0)} 分")
    for board, r in res["ranks"].items():
        print(f"  {board:7s} 順位 {r['rank'] or '-'}  スコア {r['score'] if r['score'] is not None else '-'}")
    print("■ 最近の試合")
    for h in res["recent"]:
        diff = h["ratingAfter"] - h["ratingBefore"]
        print(f"  {h['playedAt'][:19]}  vs {h['opponent']:10s} {h['result']:4s} {h['score']}-{h['opponentScore']}  レート {diff:+d}")


def cmd_leaderboard(args):
    res = game_api.call("GET", "/leaderboard", query=f"board={args.board}&limit={args.limit}")
    print(f"■ {res['board']}（キー: {res['key']}、TTL: {res['ttlSeconds']} 秒、全 {res['totalPlayers']} 人）")
    for e in res["entries"]:
        print(f"  {e['rank']:3d} 位  {e['playerId']:12s} {e['score']}")


def main():
    parser = argparse.ArgumentParser(description="スターピックのターミナル版クライアント")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("signup", "match", "me"):
        p = sub.add_parser(name)
        p.add_argument("name", help="プレイヤー名（英小文字・数字・- _ の 3〜20 文字）")
    p = sub.add_parser("connect")
    p.add_argument("name")
    p.add_argument("--server", default="127.0.0.1:7001", help="ゲームサーバーの IP:ポート")
    p.add_argument("--psid", default="", help="プレイヤーセッション ID（ローカルモードのサーバーなら不要）")
    p = sub.add_parser("leaderboard")
    p.add_argument("--board", choices=["rating", "daily", "weekly"], default="rating")
    p.add_argument("--limit", type=int, default=10)
    args = parser.parse_args()
    {"signup": cmd_signup, "match": cmd_match, "connect": cmd_connect, "me": cmd_me, "leaderboard": cmd_leaderboard}[args.command](args)


if __name__ == "__main__":
    main()
