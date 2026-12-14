"""DR 訓練の時間を計り、RTO（復旧までの時間）と RPO（失ったデータの時間幅）を記録する。

    python rto_timer.py start --scenario "東京リージョン障害（擬似）"   # 訓練を始める（時計スタート）
    python rto_timer.py watch                # 10 秒ごとに様子を見て、変化を自動で記録する（Ctrl+C で止める）
    python rto_timer.py mark "大阪へのリストアを開始"   # 人の判断・操作を手で記録する
    python rto_timer.py stop                 # 「復旧した」と宣言して時計を止める
    python rto_timer.py report               # 結果を表示し、訓練記録用の Markdown を書き出す

watch が自動で記録するもの:
  - 東京の API が 503 を返し始めた（障害の発生）
  - Route 53 のヘルスチェックが「不健全」になった（検知）
  - DNS の答えが大阪に変わった（切り替え）
  - 大阪の API が 200 を返した（サービスの復旧）
"""
import argparse
import sys
import time
from datetime import datetime

from common import DR_REGION, DRILL_DIR, iso, jst, load_record, now_utc, outputs, save_record
from failover import dns_answer, health_check_status, http_health

CURRENT = "rto-current"


def _current() -> dict:
    rec = load_record(CURRENT)
    if not rec:
        sys.exit("訓練が始まっていません。先に python rto_timer.py start を実行してください。")
    return rec


def _mark(rec: dict, event: str, auto: bool = False, key: str = "") -> None:
    rec["events"].append({"at": iso(now_utc()), "event": event, "auto": auto, "key": key})
    save_record(CURRENT, rec)
    print(f"  * {jst(now_utc())}  {'[自動] ' if auto else ''}{event}")


def _has(rec: dict, key: str) -> bool:
    return any(e.get("key") == key for e in rec["events"])


def start(args) -> None:
    old = load_record(CURRENT)
    if old and not old.get("stoppedAt"):
        print(f"前の訓練（{old['scenario']}）が終わっていません。上書きして新しく始めます。")
    rec = {"id": datetime.now().strftime("%Y%m%d-%H%M%S"), "scenario": args.scenario,
           "targetRtoMinutes": args.target_rto, "targetRpoMinutes": args.target_rpo,
           "startedAt": iso(now_utc()), "events": []}
    save_record(CURRENT, rec)
    _mark(rec, "訓練開始", key="start")
    print("次は、別のターミナルで python rto_timer.py watch を動かしてから、障害を起こします。")


def mark(args) -> None:
    rec = _current()
    _mark(rec, args.text)


def watch(args) -> None:
    rec = _current()
    primary = outputs("primary").get("ApiUrl", "")
    dr_url = outputs("dr").get("ApiUrl", "")
    print(f"様子を {args.interval} 秒ごとに見ます（Ctrl+C で止める）。シナリオ: {rec['scenario']}")
    print(f"{'時刻':8} {'東京API':>8} {'ヘルスチェック':>14} {'DNSの答え':>10} {'答えた先のAPI':>14}")
    try:
        while True:
            code_p, _ = http_health(primary)
            hc = health_check_status()
            ans = dns_answer() if hc else {}
            where = ans.get("region") if ans.get("ok") else None
            # DNS のしくみがあれば「DNS が答えた先」、なければ大阪の API を直接見る
            if where:
                target_code, _ = http_health(f"https://{ans['canonical']}/prod/")
            else:
                target_code, _ = http_health(dr_url) if code_p != 200 else (code_p, "")
            hc_text = "-" if not hc else (f"正常 {hc['ok']}/{hc['total']}" if hc["healthy"] else f"不健全 {hc['ok']}/{hc['total']}")
            where_text = {DR_REGION: "大阪"}.get(where, "東京" if where else "-")
            print(f"{time.strftime('%H:%M:%S'):8} {code_p:>8} {hc_text:>14} {where_text:>10} {target_code:>14}")

            if code_p != 200 and not _has(rec, "primary_down"):
                _mark(rec, f"東京の API が異常（HTTP {code_p}）＝障害の発生を観測", True, "primary_down")
            if hc and not hc["healthy"] and not _has(rec, "hc_unhealthy"):
                _mark(rec, "Route 53 のヘルスチェックが不健全に（検知）", True, "hc_unhealthy")
            if where == DR_REGION and not _has(rec, "dns_switched"):
                _mark(rec, "DNS の答えが大阪に切り替わった", True, "dns_switched")
            dr_serving = (where == DR_REGION or (not hc and code_p != 200)) and target_code == 200
            if dr_serving and not _has(rec, "dr_ok"):
                _mark(rec, "大阪の API が 200 を返した（サービスの復旧）", True, "dr_ok")
                print("サービスが大阪で復旧しました。データを確かめてから python rto_timer.py stop で終わります。")
            if code_p == 200 and _has(rec, "dr_ok") and not _has(rec, "primary_back"):
                _mark(rec, "東京の API が平常に戻った", True, "primary_back")
            if where and where != DR_REGION and _has(rec, "dns_switched") and not _has(rec, "dns_back"):
                _mark(rec, "DNS の答えが東京に戻った（フェイルバック）", True, "dns_back")
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print("\n見るのをやめました（記録は残っています）。")


def stop(args) -> None:
    rec = _current()
    _mark(rec, "復旧宣言（訓練の終了）", key="stop")
    rec["stoppedAt"] = iso(now_utc())
    save_record(CURRENT, rec)
    report(args)


def _at(rec: dict, key: str):
    for e in rec["events"]:
        if e.get("key") == key:
            return datetime.fromisoformat(e["at"])
    return None


def _minutes(a, b) -> str:
    if not a or not b:
        return "-"
    return f"{(b - a).total_seconds() / 60:.1f} 分"


def report(args) -> None:
    rec = _current()
    start_at = datetime.fromisoformat(rec["startedAt"])
    # 障害の発生時刻：failover.py outage の記録があればそれ、なければ watch が観測した時刻
    outage_logs = [datetime.fromisoformat(e["at"]) for e in load_record("failover-log", default=[])
                   if e["event"] == "outage" and datetime.fromisoformat(e["at"]) >= start_at]
    down = outage_logs[0] if outage_logs else _at(rec, "primary_down")
    detected = _at(rec, "hc_unhealthy")
    switched = _at(rec, "dns_switched")
    recovered = _at(rec, "dr_ok") or _at(rec, "stop")

    # RPO：使ったバックアップの時点 〜 障害の発生（その間のデータは失われた）
    restores = [r for r in load_record("restore-log", default=[])
                if r.get("pointInTime") and datetime.fromisoformat(r["finishedAt"]) >= start_at]
    point = datetime.fromisoformat(restores[-1]["pointInTime"]) if restores else None

    rto = _minutes(down, recovered)
    rpo = _minutes(point, down) if point else "-（この訓練ではリストアしていません）"
    lines = [
        f"## DR 訓練の結果（{rec['id']}）",
        "",
        f"- シナリオ: {rec['scenario']}",
        f"- 目標 RTO: {rec.get('targetRtoMinutes', '-')} 分 / 目標 RPO: {rec.get('targetRpoMinutes', '-')} 分",
        "",
        "| 区間 | 時間 |",
        "|---|---|",
        f"| 障害の発生 → 検知（ヘルスチェックが不健全） | {_minutes(down, detected)} |",
        f"| 検知 → DNS の切り替え | {_minutes(detected, switched)} |",
        f"| 障害の発生 → サービスの復旧（**RTO の実績**） | **{rto}** |",
        f"| 使ったバックアップの時点 → 障害の発生（**RPO の実績**） | **{rpo}** |",
        "",
        "| 時刻 | 出来事 |",
        "|---|---|",
    ]
    for e in rec["events"]:
        lines.append(f"| {jst(e['at'])} | {'[自動] ' if e.get('auto') else ''}{e['event']} |")
    text = "\n".join(lines) + "\n"
    print(text)
    DRILL_DIR.mkdir(exist_ok=True)
    path = DRILL_DIR / f"rto-{rec['id']}.md"
    path.write_text(text, encoding="utf-8")
    print(f"保存しました: {path}（templates/drill-record.md に貼り付けて使います）")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("start")
    p.add_argument("--scenario", default="東京リージョン障害（擬似）")
    p.add_argument("--target-rto", type=int, default=30, help="目標 RTO（分）")
    p.add_argument("--target-rpo", type=int, default=1440, help="目標 RPO（分）")
    p = sub.add_parser("watch"); p.add_argument("--interval", type=int, default=10)
    p = sub.add_parser("mark"); p.add_argument("text")
    sub.add_parser("stop")
    sub.add_parser("report")
    args = ap.parse_args()
    {"start": start, "watch": watch, "mark": mark, "stop": stop, "report": report}[args.cmd](args)


if __name__ == "__main__":
    main()
