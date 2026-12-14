"""お店にお客さんのアクセスを流し続け、10 秒ごとに「お客さんから見た様子」を表示する。

    python load.py                       # 1 秒に 5 回ほど（商品を見る 7 割・注文 3 割）を流し続ける
    python load.py --rps 10 --minutes 15 # 1 秒に 10 回・15 分で止める

表示の見方:
    OK      成功した回数
    エラー  状態コードごとの回数（0 = つながらなかった・タイムアウト）
    縮退    フォールバックで答えた回数（在庫「確認中」）
    p50/p95 応答時間（ミリ秒）。p95 = 遅いほうから 5% の位置

※ 自分のお店（この教材で作った ALB）以外には使わないでください。
"""
import argparse
import collections
import json
import random
import threading
import time
import urllib.error
import urllib.request

from stack_outputs import get

MAX_RPS = 30  # 学習用の上限（大きすぎる負荷をかけない）
SKUS = ["MUG-01", "NOTE-02", "LAMP-03", "PEN-04", "BAG-05"]
# 数量の出やすさ（1 個が半分、3 個以上は 4 回に 1 回）。06 章のバグは 3 個以上で起きる
QUANTITIES = [1] * 10 + [2] * 5 + [3] * 3 + [4] * 2


def request(url: str, body: dict | None = None, timeout: float = 15) -> tuple[int, float, dict]:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"} if data else {})
    started = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            payload = res.read()
            status = res.status
    except urllib.error.HTTPError as e:
        payload = e.read()
        status = e.code
    except Exception:  # noqa: BLE001  つながらない・タイムアウト
        return 0, (time.time() - started) * 1000, {}
    try:
        parsed = json.loads(payload)
    except ValueError:
        parsed = {}
    return status, (time.time() - started) * 1000, parsed if isinstance(parsed, dict) else {}


def percentile(values: list[float], p: float) -> int:
    if not values:
        return 0
    values = sorted(values)
    return int(values[min(len(values) - 1, int(len(values) * p))])


def main() -> None:
    parser = argparse.ArgumentParser(description="お店にアクセスを流す")
    parser.add_argument("--rps", type=float, default=5, help=f"1 秒あたりの回数（最大 {MAX_RPS}）")
    parser.add_argument("--minutes", type=float, default=60, help="何分で止めるか")
    parser.add_argument("--url", help="送り先（省略するとスタックの出力から読む）")
    args = parser.parse_args()

    base = (args.url or get("ShopUrl")).rstrip("/")
    rps = min(args.rps, MAX_RPS)
    end = time.time() + args.minutes * 60
    lock = threading.Lock()
    stats = {"ok": 0, "degraded": 0, "codes": collections.Counter(), "lat": []}
    sample_errors: list[str] = []

    def one() -> None:
        r = random.random()
        if r < 0.7:
            kind = "商品"
            status, ms, body = request(f"{base}/api/products")
        else:
            kind = "注文"
            body_in = {"sku": random.choice(SKUS), "quantity": random.choice(QUANTITIES)}
            status, ms, body = request(f"{base}/api/orders", body_in)
        with lock:
            stats["lat"].append(ms)
            if 200 <= status < 300:
                stats["ok"] += 1
                if body.get("degraded"):
                    stats["degraded"] += 1
            else:
                stats["codes"][status] += 1
                if len(sample_errors) < 2 and body.get("detail"):
                    sample_errors.append(f"{kind} {status}: {str(body['detail'])[:70]}")

    print(f"アクセスを流します: {base}  1 秒に {rps:g} 回・最大 {args.minutes:g} 分（Ctrl + C で止める）")
    print("時刻      | 回数 | OK   | エラー（状態コード×回数） | 縮退 | p50 ms | p95 ms")
    last = time.time()
    try:
        while time.time() < end:
            threading.Thread(target=one, daemon=True).start()
            time.sleep(1 / rps)
            if time.time() - last >= 10:
                with lock:
                    total = stats["ok"] + sum(stats["codes"].values())
                    codes = " ".join(f"{c if c else '接続失敗'}×{n}" for c, n in sorted(stats["codes"].items())) or "-"
                    line = (f"{time.strftime('%H:%M:%S')}  | {total:4} | {stats['ok']:4} | {codes:<25} | "
                            f"{stats['degraded']:4} | {percentile(stats['lat'], 0.5):6} | {percentile(stats['lat'], 0.95):6}")
                    errors = list(sample_errors)
                    stats.update(ok=0, degraded=0, lat=[])
                    stats["codes"].clear()
                    sample_errors.clear()
                print(line)
                for e in errors:
                    print(f"            └ 例: {e}")
                last = time.time()
    except KeyboardInterrupt:
        pass
    print("止めました")


if __name__ == "__main__":
    main()
