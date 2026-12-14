"""架空の試合結果をまとめて記録し、ランキングを動かしてみる（07 章）

  python seed_matches.py                 bot01〜bot06 の試合を 20 件記録する
  python seed_matches.py --count 50      50 件記録する
  python seed_matches.py --resend        最後に記録した試合と同じ matchId の結果をもう一度送る（06 章: 冪等性の確認）

本来、試合結果はゲームサーバー（run_servers.py）が報告します。このスクリプトは、
「ゲームサーバーと同じ立場（AWS の認証情報を持つ側）」から report-result の Lambda を直接呼びます。
プレイヤーのクライアント（play.py）は Cognito のトークンしか持たないので、この Lambda は呼べません。
"""

import argparse
import json
import random
import uuid
from datetime import datetime, timezone

import boto3

from stack_outputs import REGION, get_outputs

lambda_client = boto3.client("lambda", region_name=REGION)


def fake_result(names):
    a, b = random.sample(names, 2)
    sa, sb = random.randint(15, 45), random.randint(15, 45)
    winner = None if sa == sb else (a if sa > sb else b)
    return {
        "matchId": f"seed-{uuid.uuid4()}",
        "gameSessionId": "seed",
        "players": [{"playerId": a, "score": sa}, {"playerId": b, "score": sb}],
        "winner": winner,
        "reason": "normal",
        "picks": [],
        "endedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def resend_latest(function_name):
    """記録済みの試合を 1 件選び、同じ matchId の結果をもう一度送る。duplicate: true が返れば OK"""
    table = boto3.resource("dynamodb", region_name=REGION).Table(get_outputs()["MatchesTableName"])
    items = table.scan(Limit=20).get("Items", [])
    if not items:
        raise SystemExit("まだ試合の記録がありません。先に対戦するか、seed_matches.py を実行してください")
    item = max(items, key=lambda x: x.get("reportedAt", ""))
    rows = item["players"]
    result = {
        "matchId": item["matchId"],
        "players": [{"playerId": r["playerId"], "score": int(r["score"])} for r in rows],
        "winner": item.get("winner") or None,
    }
    print(f"もう一度送ります: {json.dumps(result, ensure_ascii=False)}")
    res = lambda_client.invoke(FunctionName=function_name, Payload=json.dumps(result).encode("utf-8"))
    print(f"返事: {res['Payload'].read().decode('utf-8')}")


def main():
    parser = argparse.ArgumentParser(description="架空の試合結果を記録する")
    parser.add_argument("--count", type=int, default=20)
    parser.add_argument("--players", type=int, default=6, help="bot01〜botNN の人数")
    parser.add_argument("--prefix", default="bot")
    parser.add_argument("--resend", action="store_true", help="記録済みの試合をもう一度送る（冪等性の確認）")
    args = parser.parse_args()

    function_name = get_outputs()["ReportResultFunctionName"]
    if args.resend:
        resend_latest(function_name)
        return
    names = [f"{args.prefix}{i:02d}" for i in range(1, args.players + 1)]
    for i in range(1, args.count + 1):
        result = fake_result(names)
        res = lambda_client.invoke(FunctionName=function_name, Payload=json.dumps(result).encode("utf-8"))
        body = json.loads(res["Payload"].read() or b"null")
        if res.get("FunctionError"):
            raise SystemExit(f"エラー: {body}")
        rows = "  ".join(f"{r['playerId']} {r['result']:4s} {r['ratingBefore']}→{r['ratingAfter']}" for r in body["players"])
        lb = "OK" if "updated" in body["leaderboard"] else f"Valkey エラー: {body['leaderboard'].get('error')}"
        print(f"{i:3d}: {rows}   ランキング更新 {lb}")


if __name__ == "__main__":
    main()
