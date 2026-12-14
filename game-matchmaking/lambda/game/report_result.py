"""試合結果の記録（ゲームサーバー側から呼ばれる。プレイヤーのクライアントからは呼べない）

受け取る形（例）:
{
  "matchId": "c0ec1a54-...",            FlexMatch のマッチ ID（ローカルのテストではゲームセッション ID）
  "gameSessionId": "arn:aws:gamelift:...",
  "players": [{"playerId": "alice", "score": 23}, {"playerId": "bot01", "score": 18}],
  "winner": "alice",                    引き分けは null
  "reason": "normal",                   normal / timeout / disconnect
  "picks": [...],                       1 手ずつの記録
  "endedAt": "2026-12-09T05:00:00Z"
}

やること:
  ① 試合結果を保存する（同じ試合を 2 回送られても、1 回分しか数えない）
  ② Elo でレーティングを計算し、プレイヤーの成績を更新する
  ③ プレイヤーごとの試合履歴を保存する
  ④ Valkey のランキング（通算レーティング・日次・週次）を更新する
"""

import json
import os
from decimal import Decimal

import boto3

import elo
import ranking
from common import DEFAULT_RATING, HISTORY_TABLE, MATCHES_TABLE, PLAYERS_TABLE, now_iso, to_plain
from valkey_lite import Valkey

dynamodb = boto3.resource("dynamodb")
players = dynamodb.Table(PLAYERS_TABLE)
matches = dynamodb.Table(MATCHES_TABLE)
history = dynamodb.Table(HISTORY_TABLE)

# 接続は Lambda の実行環境が使い回される間、再利用する
valkey = Valkey(os.environ.get("VALKEY_HOST", "localhost"), os.environ.get("VALKEY_PORT", "6379"))


def validate(result):
    ps = result.get("players") or []
    if len(ps) != 2 or ps[0].get("playerId") == ps[1].get("playerId"):
        raise ValueError("players は 2 人分（別々のプレイヤー）が必要です")
    if not result.get("matchId"):
        raise ValueError("matchId がありません")
    winner = result.get("winner")
    if winner not in (None, ps[0]["playerId"], ps[1]["playerId"]):
        raise ValueError("winner が players の中にいません")


def outcome_of(player_id, winner):
    if winner is None:
        return "draw"
    return "win" if winner == player_id else "loss"


def current_rating(player_id):
    item = players.get_item(Key={"playerId": player_id}).get("Item")
    return int(item["rating"]) if item else DEFAULT_RATING


def update_leaderboards(rows):
    """④ Valkey の Sorted Set を更新する。失敗しても DynamoDB の記録は正しいので、エラーにはしない"""
    try:
        daily, weekly = ranking.daily_key(), ranking.weekly_key()
        for row in rows:
            pid = row["playerId"]
            valkey.zadd(ranking.rating_key(), row["ratingAfter"], pid)  # 通算: 最新のレーティングで上書き
            points = ranking.POINTS[row["result"]]
            valkey.zincrby(daily, points, pid)  # 日次: 点数を足していく
            valkey.zincrby(weekly, points, pid)  # 週次: 同上
        # 期限（TTL）を付けて、古い日・週のキーが自動で消えるようにする
        valkey.expire(daily, ranking.DAILY_TTL_SECONDS)
        valkey.expire(weekly, ranking.WEEKLY_TTL_SECONDS)
        return {"updated": [ranking.rating_key(), daily, weekly]}
    except Exception as err:  # noqa: BLE001 学習用: ランキングの失敗で試合結果を失わないようにする
        print(json.dumps({"event": "valkey-error", "error": repr(err)}))
        return {"error": repr(err)}


def handler(event, context):
    result = event if isinstance(event, dict) else json.loads(event)
    validate(result)
    match_id = result["matchId"]
    ended_at = result.get("endedAt") or now_iso()
    (p0, p1) = result["players"]
    winner = result.get("winner")

    # ② レーティングの計算（試合前の値を読んでから）
    r0, r1 = current_rating(p0["playerId"]), current_rating(p1["playerId"])
    score0 = {"win": 1.0, "draw": 0.5, "loss": 0.0}[outcome_of(p0["playerId"], winner)]
    new0, new1 = elo.update(r0, r1, score0)

    rows = [
        {"playerId": p0["playerId"], "opponent": p1["playerId"], "score": p0.get("score", 0),
         "opponentScore": p1.get("score", 0), "result": outcome_of(p0["playerId"], winner),
         "ratingBefore": r0, "ratingAfter": new0},
        {"playerId": p1["playerId"], "opponent": p0["playerId"], "score": p1.get("score", 0),
         "opponentScore": p0.get("score", 0), "result": outcome_of(p1["playerId"], winner),
         "ratingBefore": r1, "ratingAfter": new1},
    ]

    # ① 試合結果を保存。同じ matchId がすでにあれば、二重に数えないようここで終わる（冪等性）
    try:
        matches.put_item(
            Item={
                "matchId": match_id,
                "gameSessionId": result.get("gameSessionId", ""),
                "players": rows,
                "winner": winner or "",
                "reason": result.get("reason", "normal"),
                "picks": json.dumps(result.get("picks", []), ensure_ascii=False),
                "endedAt": ended_at,
                "reportedAt": now_iso(),
            },
            ConditionExpression="attribute_not_exists(matchId)",
        )
    except matches.meta.client.exceptions.ConditionalCheckFailedException:
        print(json.dumps({"event": "duplicate-report", "matchId": match_id}))
        return {"matchId": match_id, "duplicate": True}

    for row in rows:
        counter = {"win": "wins", "loss": "losses", "draw": "draws"}[row["result"]]
        # ② 成績の更新（勝ち・負け・引き分けの数は ADD で 1 増やす）
        players.update_item(
            Key={"playerId": row["playerId"]},
            UpdateExpression="SET rating = :r, lastPlayedAt = :t ADD #c :one, games :one",
            ExpressionAttributeNames={"#c": counter},
            ExpressionAttributeValues={":r": row["ratingAfter"], ":t": ended_at, ":one": 1},
        )
        # ③ 試合履歴（プレイヤーごと・新しい順に並べられるよう、ソートキーは「日時#試合 ID」）
        history.put_item(
            Item={
                "playerId": row["playerId"],
                "playedAt": f"{ended_at}#{match_id}",
                "matchId": match_id,
                "opponent": row["opponent"],
                "result": row["result"],
                "score": Decimal(str(row["score"])),
                "opponentScore": Decimal(str(row["opponentScore"])),
                "ratingBefore": row["ratingBefore"],
                "ratingAfter": row["ratingAfter"],
            }
        )

    lb = update_leaderboards(rows)
    summary = {"matchId": match_id, "players": rows, "leaderboard": lb}
    print(json.dumps({"event": "match-recorded", **to_plain(summary)}, ensure_ascii=False))
    return to_plain(summary)
