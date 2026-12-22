"""06 章：API に同時にたくさんリクエストを送り、ステータスコードと実行環境を数える。

★ 標準ライブラリだけで動きます（AWS の認証情報は不要）。
★ 自分の API だけに使ってください。

使い方:
  python burst.py https://xxxx.execute-api.ap-northeast-1.amazonaws.com
  python burst.py <URL> --requests 40 --concurrency 10
  python burst.py <URL> --rounds 3 --interval 5   # 5 秒おきに 3 回くり返す

表示されるもの:
  - ステータスコードごとの件数（200 / 429 / 500 など）
  - 応答を返した実行環境（envId）ごとの件数と、そのうちコールドスタートだった件数
  - 応答時間（最小・中央値・最大）
"""
import argparse
import json
import statistics
import time
import urllib.error
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor


def one_request(url: str, timeout: float) -> dict:
    started = time.perf_counter()
    status, env_id, cold = 0, "-", False
    try:
        with urllib.request.urlopen(url, timeout=timeout) as res:
            status = res.status
            data = json.loads(res.read().decode("utf-8"))
            meta = data.get("meta", {})
            env_id = meta.get("envId", "-")
            cold = bool(meta.get("coldStart"))
    except urllib.error.HTTPError as e:  # 4xx / 5xx もここで数える
        status = e.code
    except Exception as e:  # タイムアウト・接続エラー
        status = f"ERR({type(e).__name__})"
    ms = (time.perf_counter() - started) * 1000
    return {"status": status, "envId": env_id, "cold": cold, "ms": ms}


def run_round(url: str, requests: int, concurrency: int, timeout: float) -> None:
    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        results = list(pool.map(lambda _: one_request(url, timeout), range(requests)))

    statuses = Counter(str(r["status"]) for r in results)
    print("  ステータスコード: " + "  ".join(f"{k}={v}" for k, v in sorted(statuses.items())))

    envs = Counter(r["envId"] for r in results if r["envId"] != "-")
    colds = Counter(r["envId"] for r in results if r["cold"])
    if envs:
        print(f"  実行環境の数: {len(envs)}（コールドスタート {sum(colds.values())} 件）")
        for env_id, n in envs.most_common():
            mark = "  ← 新しく作られた" if colds.get(env_id) else ""
            print(f"    envId={env_id}: {n} 件{mark}")

    times = [r["ms"] for r in results]
    print(f"  応答時間(ms): 最小 {min(times):.0f} / 中央値 {statistics.median(times):.0f} / 最大 {max(times):.0f}")


def main() -> None:
    parser = argparse.ArgumentParser(description="API に同時にリクエストを送って様子を見る")
    parser.add_argument("api_url", help="API Gateway の URL（/notices は付けても付けなくてもよい）")
    parser.add_argument("--requests", type=int, default=20, help="1 回に送る件数（既定 20、最大 200）")
    parser.add_argument("--concurrency", type=int, default=5, help="同時に送る数（既定 5、最大 20）")
    parser.add_argument("--rounds", type=int, default=1, help="くり返す回数（既定 1、最大 10）")
    parser.add_argument("--interval", type=float, default=3.0, help="くり返すときの間隔（秒）")
    parser.add_argument("--timeout", type=float, default=35.0, help="1 件のタイムアウト（秒）")
    args = parser.parse_args()

    # 学習用なので、送りすぎないように上限を付ける
    requests = max(1, min(args.requests, 200))
    concurrency = max(1, min(args.concurrency, 20))
    rounds = max(1, min(args.rounds, 10))

    base = args.api_url.rstrip("/")
    url = base if base.endswith("/notices") else base + "/notices"
    print(f"GET {url}  を {requests} 件（同時 {concurrency}）× {rounds} 回\n")

    for i in range(1, rounds + 1):
        print(f"■ {i} 回目")
        run_round(url, requests, concurrency, args.timeout)
        if i < rounds:
            time.sleep(args.interval)
        print()


if __name__ == "__main__":
    main()
