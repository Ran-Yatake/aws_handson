"""問い合わせの症状が直ったかを確かめる。

★ 設定は変えません。AWS の情報を読むことと、自分の環境への少しのリクエストだけを行います。
★ 原因は言いません。確認できた症状だけを表示します。

使い方:
  python check.py 3          （03〜05 章の問い合わせ番号）
  python check.py final      （07 章の総合問題）
  python check.py 3 --region ap-northeast-1

終了コード: 0 = 直りました ／ 1 = まだ直っていません ／ 2 = 調べられませんでした
"""
import argparse
import json
import sys
import time
import urllib.error
import urllib.request
import uuid

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

POLL_SECONDS = 15  # 待つ間に、状態を見に行く間隔


class CannotCheck(Exception):
    """症状を調べる前に止まったとき"""


class Env:
    """1 つのシナリオの環境。出力（URL や関数の名前）はスタックから読む"""

    def __init__(self, number: str, region: str):
        self.region = region
        self.stack = "NagisaDrillFinal" if number == "final" else f"NagisaDrill{int(number):02d}"
        try:
            stacks = self.client("cloudformation").describe_stacks(StackName=self.stack)["Stacks"]
        except ClientError as e:
            if "does not exist" in str(e):
                raise CannotCheck(f"スタック {self.stack} がありません。番号とリージョン（{region}）、デプロイしたかを確かめてください。")
            raise
        if not stacks[0]["StackStatus"].endswith("_COMPLETE") or stacks[0]["StackStatus"].startswith("DELETE"):
            raise CannotCheck(f"スタック {self.stack} の状態が {stacks[0]['StackStatus']} です。デプロイが終わってから調べてください。")
        self.out = {o["OutputKey"]: o["OutputValue"] for o in stacks[0].get("Outputs", [])}

    def client(self, service: str):
        # 関数の答えを待てるように、読み取りの待ち時間を長くする。同じ関数を 2 回呼ばないよう、再試行はしない
        config = Config(read_timeout=90, retries={"total_max_attempts": 1})
        return boto3.client(service, region_name=self.region, config=config)

    def invoke(self, payload: dict) -> dict:
        """関数を 1 回呼び、答えを返す。関数が異常終了したら空の辞書"""
        r = self.client("lambda").invoke(FunctionName=self.out["FunctionName"], Payload=json.dumps(payload).encode())
        body = json.loads(r["Payload"].read() or b"null")
        return body if isinstance(body, dict) and not r.get("FunctionError") else {}


def http(url: str, method: str = "GET", headers: dict | None = None, body: dict | None = None, timeout: int = 40):
    """(状態コード, 小文字にしたヘッダー, 本文)。つながらないときは状態コードが 0"""
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={"User-Agent": "drill-check", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, {k.lower(): v for k, v in e.headers.items()}, e.read().decode("utf-8", "replace")
    except OSError:
        return 0, {}, ""


def shown(status: int) -> str:
    return f"状態コード {status}" if status else "応答がなく、時間切れ"


# ---------------------------------------------------------------- 1 本ずつの確認。症状の一覧を返す（空なら解決）


def check01(env: Env) -> list:
    status, _, body = http(env.out["SiteUrl"], timeout=15)
    return [] if status == 200 and "かもめベーカリー" in body else [f"お店のサイトが開きません（{shown(status)}）"]


def check02(env: Env) -> list:
    found = []
    for path, name in (("", "トップページ（/）"), ("index.html", "/index.html"), ("css/style.css", "見た目の設定（CSS）"),
                       ("photos/sea.svg", "写真 1"), ("photos/hill.svg", "写真 2")):
        status, _, _ = http(env.out["SiteUrl"] + path)
        if status != 200:
            found.append(f"{name} が表示できません（{shown(status)}）")
    return found


def check03(env: Env) -> list:
    found = []
    if [b.get("bookId") for b in env.invoke({"bookId": "B-001"}).get("books", [])] != ["B-001"]:
        found.append("本の番号で検索できません")
    if len(env.invoke({"shelf": "ehon"}).get("books", [])) != 2:
        found.append("棚の名前で検索できません")
    return found


def check04(env: Env) -> list:
    found = []
    status, _, body = http(env.out["SiteUrl"])
    if status != 200 or "みなと食堂" not in body:
        found.append(f"サイトが開きません（{shown(status)}）")
    elb = env.client("elbv2")
    arn = elb.describe_target_groups(Names=["nagisa-s04-web"])["TargetGroups"][0]["TargetGroupArn"]
    states = [t["TargetHealth"]["State"] for t in elb.describe_target_health(TargetGroupArn=arn)["TargetHealthDescriptions"]]
    if not states or any(s != "healthy" for s in states):
        found.append(f"ロードバランサーの画面で、サーバーが正常（healthy）になっていません（いま: {', '.join(states) or '登録なし'}）")
    return found


def check05(env: Env) -> list:
    found = []
    for parcels in (3, 60):
        status, _, body = http(f"{env.out['ApiUrl']}/estimate?parcels={parcels}")
        if status != 200 or '"yen"' not in body:
            found.append(f"{parcels} 箱の見積もりが失敗します（{shown(status)}）")
    return found


def check06(env: Env) -> list:
    slip = f"CHECK-{uuid.uuid4().hex[:6]}"
    print(f"  伝票 {slip} を 1 枚だけ注文しています（30〜40 秒かかります）")
    count = env.invoke({"slip": slip}).get("printedCount", 0)
    if count == 1:
        return []
    return [f"1 枚の伝票が {count} 回印刷されました" if count else "伝票が 1 枚も印刷されません"]


def check07(env: Env) -> list:
    """ブラウザーと同じ順番と条件で確かめる"""
    origin = "http://localhost:8000"
    api = env.out["ApiUrl"]

    def origin_ok(h: dict) -> bool:
        return h.get("access-control-allow-origin") in (origin, "*")

    def listed(h: dict, name: str, value: str) -> bool:
        values = {v.strip().lower() for v in h.get(name, "").split(",")}
        return value in values or "*" in values

    found = []
    status, headers, _ = http(f"{api}/lessons", headers={"Origin": origin})
    if status != 200 or not origin_ok(headers):
        found.append("ブラウザーで、教室の一覧が表示できません")
    status, headers, _ = http(f"{api}/entries", "OPTIONS", {
        "Origin": origin, "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "content-type"})
    allowed = (200 <= status < 300 and origin_ok(headers) and listed(headers, "access-control-allow-headers", "content-type")
               and (listed(headers, "access-control-allow-methods", "post")))
    if allowed:
        status, headers, _ = http(f"{api}/entries", "POST", {"Origin": origin, "Content-Type": "application/json"},
                                  {"lessonId": "kids"})
        allowed = status == 201 and origin_ok(headers)
    if not allowed:
        found.append("ブラウザーの画面から申し込めません")
    return found


def check08(env: Env) -> list:
    print("  集計係を 1 回動かしています（最大 30 秒ほどかかります）")
    return [] if env.invoke({}).get("total") == 1050 else ["来館者数の集計が失敗します"]


def check09(env: Env) -> list:
    return [] if env.invoke({}).get("balance") == 63600 else ["帳簿を開けません"]


def check10(env: Env) -> list:
    cw = env.client("cloudwatch")

    def wait(goal: str, seconds: int, temp: float | None, give_up: str = "") -> bool:
        """アラームが goal になるまで待つ。temp があれば、その温度を送り続ける"""
        end, sent = time.monotonic() + seconds, 0.0
        while True:
            now = time.monotonic()
            if temp is not None and (not sent or now - sent >= 30):
                env.invoke({"temp": temp})
                sent = now
            time.sleep(POLL_SECONDS)
            state = cw.describe_alarms(AlarmNames=[env.out["AlarmName"]])["MetricAlarms"][0]["StateValue"]
            print(f"  …アラームの状態: {state}")
            if state == goal:
                return True
            if state == give_up or time.monotonic() > end:
                return False

    print("  1/3 温度が上がったとき（-5℃ を送ります。最大 4 分）")
    if not wait("ALARM", 240, -5):
        return ["冷凍庫が -5℃ になっても、アラームが鳴りません"]
    print("  2/3 正常に戻ったとき（-20℃ を送ります。最大 4 分）")
    if not wait("OK", 240, -20):
        return ["冷凍庫が -20℃ の正常な温度でも、アラームが鳴ったままです"]
    print("  3/3 温度計からの連絡が途切れたとき（何も送りません。最大 10 分）")
    if not wait("ALARM", 600, None, give_up="INSUFFICIENT_DATA"):
        return ["温度計からの連絡が途切れても、アラームが鳴りません"]
    return []


def check_final(env: Env) -> list:
    api = env.out["ApiUrl"]
    status, _, body = http(f"{api}/orders", "POST", {"Content-Type": "application/json"}, {"item": "note", "count": 2})
    if status != 202:
        return [f"注文を送っても、受け付けられません（{shown(status)}）"]
    order_id = json.loads(body)["orderId"]
    print(f"  注文 {order_id} の控えを待っています（最大 90 秒）")
    end = time.monotonic() + 90
    while True:
        status, _, body = http(f"{api}/orders/{order_id}")
        if status == 200 and json.loads(body).get("receipt", {}).get("orderId") == order_id:
            return []
        if time.monotonic() > end:
            return [f"注文は受け付けられますが、控えを見られません（{shown(status)}）"]
        time.sleep(POLL_SECONDS / 3)


CHECKS = {"1": check01, "2": check02, "3": check03, "4": check04, "5": check05, "6": check06, "7": check07,
          "8": check08, "9": check09, "10": check10, "final": check_final}


def main() -> int:
    p = argparse.ArgumentParser(description="問い合わせの症状が直ったかを確かめる（設定は変えません）")
    p.add_argument("number", help="問い合わせの番号（1〜10）か final")
    p.add_argument("--region", default="ap-northeast-1")
    a = p.parse_args()
    number = a.number.lstrip("0")
    if number not in CHECKS:
        p.error("番号は 1〜10 か final を指定してください")
    try:
        env = Env(number, a.region)
        print(f"■ {env.stack} を確認しています")
        found = CHECKS[number](env)
    except CannotCheck as e:
        print(f"調べられませんでした: {e}")
        return 2
    except (ClientError, BotoCoreError) as e:
        code = e.response["Error"]["Code"] if isinstance(e, ClientError) else type(e).__name__
        print(f"調べられませんでした（{code}）。認証情報と、README の「check.py に必要な権限」を確かめてください。")
        return 2
    if found:
        print("\n✗ まだ直っていません。確認できた症状:")
        for s in found:
            print(f"  - {s}")
        print("\n直した直後なら、反映まで 1〜5 分かかることがあります。前と症状が変わっていないかも、見比べてください。")
        return 1
    print("\n✓ 直りました。症状は確認できませんでした。調査メモに「何を、なぜ直したか」を書きましょう。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
