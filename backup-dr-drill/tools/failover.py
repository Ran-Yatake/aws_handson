"""東京の予約 API を「擬似障害」にする・戻す。切り替えの様子を見る。

    python failover.py status          # 東京・大阪の API、ヘルスチェック、DNS の答えを 1 回見る
    python failover.py outage --yes    # 擬似障害：東京の API がすべて 503 を返すようにする
    python failover.py recover --yes   # 東京の API を平常に戻す
    python failover.py dns             # DNS の確認役（大阪の VPC の中の Lambda）に名前を引いてもらう

注意：本物の「リージョンの障害」は起こせません。この教材では、東京の Lambda が SSM パラメータの
スイッチ（on / off）を読み、on なら 503 を返すことで「東京が止まった」ように見せています。
"""
import argparse
import json
import urllib.error
import urllib.request

import boto3
from botocore.exceptions import ClientError

from common import (DR_REGION, PRIMARY_REGION, append_log, confirm, iso, now_utc, outputs, out)


def http_health(api_url: str, timeout: float = 5.0) -> tuple:
    """/health を呼び、(HTTP ステータス, 中身の status) を返す。"""
    url = api_url.rstrip("/") + "/health"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            body = json.loads(r.read().decode("utf-8") or "{}")
            return r.status, body.get("status", "")
    except urllib.error.HTTPError as e:
        try:
            body = json.loads(e.read().decode("utf-8") or "{}")
        except ValueError:
            body = {}
        return e.code, body.get("status", "")
    except Exception as e:  # タイムアウト・名前が引けないなど
        return 0, type(e).__name__


def maintenance_value() -> str:
    ssm = boto3.client("ssm", region_name=PRIMARY_REGION)
    return ssm.get_parameter(Name=out("primary", "MaintenanceParam"))["Parameter"]["Value"]


def set_maintenance(value: str) -> None:
    boto3.client("ssm", region_name=PRIMARY_REGION).put_parameter(
        Name=out("primary", "MaintenanceParam"), Value=value, Type="String", Overwrite=True)


def health_check_status() -> dict:
    """Route 53 のヘルスチェックを、見張り役ごとの結果から集計する（DNS のスタックがあるときだけ）。"""
    dns = outputs("dns", required=False)
    if not dns:
        return {}
    r53 = boto3.client("route53")
    reports = r53.get_health_check_status(HealthCheckId=dns["HealthCheckId"])["HealthCheckObservations"]
    ok = sum(1 for o in reports if o["StatusReport"]["Status"].startswith("Success"))
    total = len(reports)
    # Route 53 は、見張り役の 18% より多くが「正常」と答えれば正常とみなす
    healthy = total > 0 and ok / total > 0.18
    sample = reports[0]["StatusReport"]["Status"][:70] if reports else ""
    return {"ok": ok, "total": total, "healthy": healthy, "sample": sample}


def dns_answer() -> dict:
    dns = outputs("dns", required=False)
    if not dns:
        return {}
    lam = boto3.client("lambda", region_name=DR_REGION)
    res = lam.invoke(FunctionName=dns["ProbeFunctionName"], Payload=b"{}")
    return json.loads(res["Payload"].read().decode("utf-8") or "{}")


def region_label(region: str) -> str:
    return {PRIMARY_REGION: "東京", DR_REGION: "大阪"}.get(region, region)


def status(args) -> None:
    print(f"■ 擬似障害のスイッチ: {maintenance_value()}")
    for which, label in (("primary", "東京"), ("dr", "大阪")):
        url = outputs(which, required=False).get("ApiUrl")
        if url:
            code, st = http_health(url)
            print(f"■ {label}の API /health: HTTP {code} {st}")
    hc = health_check_status()
    if hc:
        mark = "正常" if hc["healthy"] else "不健全"
        print(f"■ Route 53 ヘルスチェック: {mark}（正常と答えた見張り役 {hc['ok']}/{hc['total']}）")
        print(f"    例: {hc['sample']}")
        ans = dns_answer()
        if ans.get("ok"):
            print(f"■ DNS の答え: {ans['name']} → {ans['canonical']}（{region_label(ans['region'])}）")
        else:
            print(f"■ DNS の答え: 引けませんでした {ans.get('error', '')}")
    else:
        print("■ Route 53: 切り替えのしくみ（BackupDrDrillDnsStack）はまだありません（07 章で作ります）")


def outage(args) -> None:
    print("予定: 東京の予約 API を擬似障害にする（すべて 503 を返す）")
    if not confirm(args.yes, "擬似障害にする"):
        return
    set_maintenance("on")
    append_log("failover-log", {"event": "outage", "at": iso(now_utc())})
    print("擬似障害にしました。5 秒ほどで、東京の API が 503 を返し始めます。")
    print("rto_timer.py watch を動かしていれば、自動で記録されます。")


def recover(args) -> None:
    print("予定: 東京の予約 API を平常に戻す")
    if not confirm(args.yes, "戻す"):
        return
    set_maintenance("off")
    append_log("failover-log", {"event": "recover", "at": iso(now_utc())})
    print("平常に戻しました。ヘルスチェックが「正常」に戻ると、DNS は東京を指すようになります。")


def dns(args) -> None:
    ans = dns_answer()
    if not ans:
        print("切り替えのしくみ（BackupDrDrillDnsStack）がまだありません（07 章で作ります）。")
        return
    print(json.dumps(ans, ensure_ascii=False, indent=2))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    p = sub.add_parser("outage"); p.add_argument("--yes", action="store_true")
    p = sub.add_parser("recover"); p.add_argument("--yes", action="store_true")
    sub.add_parser("dns")
    args = ap.parse_args()
    try:
        {"status": status, "outage": outage, "recover": recover, "dns": dns}[args.cmd](args)
    except ClientError as e:
        raise SystemExit(f"AWS の呼び出しに失敗しました: {e.response['Error']['Code']} {e.response['Error'].get('Message', '')}")


if __name__ == "__main__":
    main()
