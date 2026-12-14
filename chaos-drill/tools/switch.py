"""アプリの「わざと壊す」スイッチと「改善モード」を切り替える（Parameter Store を書き換える）。

アプリは 10 秒ごとに設定を読み直すので、デプロイしなくても 10〜20 秒で効きます。

    python switch.py show                       # いまの設定を表示する
    python switch.py scenario bug               # 06 章のシナリオ（下の SCENARIOS）を入れる
    python switch.py scenario slow-inventory
    python switch.py scenario pool-exhausted
    python switch.py mystery                    # 4 つのシナリオから 1 つを、名前を言わずに入れる（1 人で 06 章をするとき）
    python switch.py set orders error_rate=0.2  # 細かく設定する（サービス名 キー=値 ...）
    python switch.py reset                      # 壊すスイッチをすべて元に戻す
    python switch.py resilience after           # 07 章: 改善後（タイムアウト・リトライ・サーキットブレーカー・フォールバック）
    python switch.py resilience before          # 改善前に戻す
"""
import argparse
import json
import random

import boto3

from stack_outputs import REGION, get

ssm = boto3.client("ssm", region_name=REGION)

DEFAULT_FAULTS = {
    "storefront": {"latency_ms": 0, "error_rate": 0},
    "orders": {"latency_ms": 0, "error_rate": 0, "bug": False},
    "inventory": {"latency_ms": 0, "error_rate": 0, "db_pool_size": 10, "db_hold_ms": 0},
}

# 06 章で使う「なぞの障害」。答えは 06 章の解答例にあります（先に見ないこと）
SCENARIOS = {
    "bug": {"orders": {"bug": True}},
    "slow-inventory": {"inventory": {"latency_ms": 1500}},
    "pool-exhausted": {"inventory": {"db_pool_size": 2, "db_hold_ms": 400}},
    "flaky-orders": {"orders": {"error_rate": 0.3}},
}

PROFILES = {
    "before": {
        "mode": "before", "timeout_s": 30, "retries": 0, "backoff_ms": 100,
        "circuit_breaker": False, "cb_failure_threshold": 5, "cb_reset_s": 15, "fallback": False,
    },
    "after": {
        "mode": "after", "timeout_s": 1.0, "retries": 2, "backoff_ms": 100,
        "circuit_breaker": True, "cb_failure_threshold": 5, "cb_reset_s": 15, "fallback": True,
    },
}


def read(name: str) -> dict:
    return json.loads(ssm.get_parameter(Name=name)["Parameter"]["Value"])


def write(name: str, value: dict) -> None:
    ssm.put_parameter(Name=name, Value=json.dumps(value, ensure_ascii=False), Type="String", Overwrite=True)


def parse_value(text: str):
    low = text.lower()
    if low in ("true", "false"):
        return low == "true"
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        return text


def show() -> None:
    faults = read(get("FaultsParamName"))
    res = read(get("ResilienceParamName"))
    print("■ わざと壊すスイッチ（/chaos-drill/faults）")
    for svc, default in DEFAULT_FAULTS.items():
        cur = {**default, **faults.get(svc, {})}
        changed = {k: v for k, v in cur.items() if default.get(k) != v}
        mark = f"  ← 変更あり: {changed}" if changed else ""
        print(f"  {svc:<11} {json.dumps(cur, ensure_ascii=False)}{mark}")
    print("■ 改善モード（/chaos-drill/resilience）")
    print(f"  {json.dumps(res, ensure_ascii=False)}")


def main() -> None:
    parser = argparse.ArgumentParser(description="わざと壊すスイッチと改善モードを切り替える")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("show")
    sub.add_parser("reset")
    p = sub.add_parser("scenario")
    p.add_argument("name", choices=sorted(SCENARIOS))
    sub.add_parser("mystery")
    p = sub.add_parser("set")
    p.add_argument("service", choices=sorted(DEFAULT_FAULTS))
    p.add_argument("pairs", nargs="+", help="キー=値（例: latency_ms=500 error_rate=0.1）")
    p = sub.add_parser("resilience")
    p.add_argument("profile", choices=sorted(PROFILES))
    args = parser.parse_args()

    if args.cmd == "show":
        show()
        return
    if args.cmd == "resilience":
        write(get("ResilienceParamName"), PROFILES[args.profile])
        print(f"改善モードを {args.profile} にしました（10〜20 秒で効きます）")
        show()
        return

    name = get("FaultsParamName")
    if args.cmd == "reset":
        write(name, DEFAULT_FAULTS)
        print("壊すスイッチをすべて元に戻しました（10〜20 秒で効きます）")
    elif args.cmd in ("scenario", "mystery"):
        scenario = args.name if args.cmd == "scenario" else random.choice(sorted(SCENARIOS))
        faults = json.loads(json.dumps(DEFAULT_FAULTS))  # ほかのシナリオは消してから入れる
        for svc, values in SCENARIOS[scenario].items():
            faults[svc].update(values)
        write(name, faults)
        label = f"シナリオ「{scenario}」" if args.cmd == "scenario" else "なぞの障害"
        print(f"{label}を入れました（10〜20 秒で効きます）。何が起きているか、調べてみましょう")
        print("（答え合わせは python switch.py show。調べ終わるまで見ないこと）")
    elif args.cmd == "set":
        faults = {**DEFAULT_FAULTS, **read(name)}
        for pair in args.pairs:
            if "=" not in pair:
                raise SystemExit(f"キー=値 の形で書いてください: {pair}")
            key, value = pair.split("=", 1)
            if key not in DEFAULT_FAULTS[args.service]:
                raise SystemExit(f"{args.service} に {key} というスイッチはありません: {list(DEFAULT_FAULTS[args.service])}")
            faults.setdefault(args.service, {})[key] = parse_value(value)
        write(name, faults)
        print("設定しました（10〜20 秒で効きます）")
    if args.cmd not in ("scenario", "mystery"):
        show()


if __name__ == "__main__":
    main()
