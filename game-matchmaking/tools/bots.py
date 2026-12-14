"""ボット（疑似プレイヤー）を何人も同時にマッチングさせて、FlexMatch の動きを観察する（05 章）

  python bots.py                                   bot01〜bot06 が一度にマッチングして対戦する
  python bots.py --ratings 800,850,1000,1050,1300,1350   最初にボットのレーティングを決めてから始める
  python bots.py --count 8 --rounds 3              8 人で 3 回ずつ対戦する
  python bots.py --delay 0,0,0,0,0,40              6 人目だけ 40 秒遅れてマッチングを始める

ボットの強さはレーティングで変わります（レーティングが高いほど、点数の大きい方をきちんと選ぶ）。
"""

import argparse
import random
import threading
import time

import boto3

import game_api
from stack_outputs import REGION, get_outputs
from starpick_client import play_game, points

print_lock = threading.Lock()
results = []


def say(text):
    with print_lock:
        print(f"[{time.strftime('%H:%M:%S')}] {text}", flush=True)


def set_ratings(names, ratings):
    """ボットのレーティングを DynamoDB に直接書く（管理者用の操作。学生の認証情報で実行する）"""
    table = boto3.resource("dynamodb", region_name=REGION).Table(get_outputs()["PlayersTableName"])
    for name, rating in zip(names, ratings):
        table.update_item(
            Key={"playerId": name},
            UpdateExpression="SET rating = :r",
            ExpressionAttributeValues={":r": rating},
        )
        say(f"{name} のレーティングを {rating} にしました")


def bot_chooser(rating):
    """レーティングが低いボットほど、ときどきわざと小さい方を取る"""
    mistake_rate = min(0.6, max(0.05, (1400 - rating) / 1000))

    def choose(state):
        time.sleep(0.3)  # 観察しやすいように、少し考えるふり
        cards = state["cards"]
        best = "L" if points(cards[0]) >= points(cards[-1]) else "R"
        if random.random() < mistake_rate:
            return "R" if best == "L" else "L"
        return best

    return choose


def run_bot(name, rating, rounds, delay):
    time.sleep(delay)
    for round_no in range(1, rounds + 1):
        say(f"{name}（レート {rating}）マッチング開始 [{round_no}/{rounds}]")

        def on_update(status, ticket, elapsed):
            if status == "COMPLETED":
                say(f"{name}: 成立！ 相手 {', '.join(ticket.get('opponents', []))}（{elapsed:.1f} 秒）")
            elif status in ("TIMED_OUT", "FAILED", "CANCELLED"):
                say(f"{name}: {status}（{elapsed:.1f} 秒）")

        try:
            ticket = game_api.wait_for_match(name, on_update)
        except game_api.ApiError as err:
            say(f"{name}: API エラー {err}")
            return
        row = {"bot": name, "rating": rating, "status": ticket["status"], "waited": ticket.get("waitedSeconds")}
        if ticket["status"] == "COMPLETED":
            opponent = (ticket.get("opponents") or ["?"])[0]
            end = play_game(ticket["ipAddress"], ticket["port"], name, ticket["playerSessionId"],
                            bot_chooser(rating), show=lambda _text: None)
            winner = (end or {}).get("winner")
            row.update({"opponent": opponent, "result": "draw" if winner is None else ("win" if winner == name else "loss")})
        with print_lock:
            results.append(row)
        rating = current_rating(name, rating)
        time.sleep(1)


def current_rating(name, fallback):
    try:
        res = game_api.call("GET", "/me", game_api.id_token(name))
        return int(res["player"]["rating"])
    except Exception:  # noqa: BLE001
        return fallback


def main():
    parser = argparse.ArgumentParser(description="ボットをまとめてマッチングさせる")
    parser.add_argument("--count", type=int, default=6, help="ボットの人数")
    parser.add_argument("--prefix", default="bot", help="ボットの名前の頭（bot01, bot02, …）")
    parser.add_argument("--ratings", help="カンマ区切りで、ボットごとのレーティングを最初に設定する")
    parser.add_argument("--delay", help="カンマ区切りで、ボットごとにマッチングを始めるまでの秒数")
    parser.add_argument("--rounds", type=int, default=1, help="1 人あたりの対戦回数")
    args = parser.parse_args()

    names = [f"{args.prefix}{i:02d}" for i in range(1, args.count + 1)]
    for name in names:
        game_api.signup(name)  # 未登録なら登録（登録済みなら何もしない）

    ratings = [1000] * len(names)
    if args.ratings:
        ratings = [int(x) for x in args.ratings.split(",")][: len(names)]
        ratings += [1000] * (len(names) - len(ratings))
        set_ratings(names, ratings)
    else:
        ratings = [current_rating(n, 1000) for n in names]
    delays = [0.0] * len(names)
    if args.delay:
        given = [float(x) for x in args.delay.split(",")]
        delays = (given + [0.0] * len(names))[: len(names)]

    threads = [
        threading.Thread(target=run_bot, args=(n, r, args.rounds, d)) for n, r, d in zip(names, ratings, delays)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    print()
    print("■ 結果（待ち時間・レート差を見て、ルールセットの効き方を確かめよう）")
    rating_of = dict(zip(names, ratings))
    for r in sorted(results, key=lambda x: x["bot"]):
        opp = r.get("opponent", "-")
        diff = abs(rating_of[opp] - r["rating"]) if opp in rating_of else "-"
        print(f"  {r['bot']:6s} レート {r['rating']:5d}  {r['status']:10s} 待ち {r['waited'] or '-':>5} 秒  "
              f"相手 {opp:6s} レート差 {diff}  {r.get('result', '')}")


if __name__ == "__main__":
    main()
