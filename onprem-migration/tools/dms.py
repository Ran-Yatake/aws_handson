"""DMS の準備と操作

  python dms.py certs     2 つの CA 証明書を infra/certs に取り込む（古いサーバーの準備のあと）
  python dms.py test      エンドポイントの接続テスト
  python dms.py start     タスクを始める・続きから再開する（状態を見て決める）
  python dms.py status    タスク・表・遅れ・検証の状態を見る
  python dms.py stop      タスクを止める
  python dms.py keys-on   移行先で、外部キーの確認を効かせる（フルロードのあと、再開する前に）
  python dms.py keys-off  移行先で、外部キーの確認を休む（フルロードをやり直す前に）
  python dms.py reload    フルロードを最初からやり直す（先に asagiri-prepare-target --recreate と keys-off）
"""
import datetime
import pathlib
import time
import urllib.request

from botocore.exceptions import ClientError

import common

CERTS = pathlib.Path(__file__).resolve().parent.parent / "infra" / "certs"
RDS_CA_URL = f"https://truststore.pki.rds.amazonaws.com/{common.REGION}/{common.REGION}-bundle.pem"
NAME = "onprem-migration-dms"
KEYS_OFF = "Initstmt=SET FOREIGN_KEY_CHECKS=0;"


def save_certs(ssm, folder, download):
    try:
        source = ssm.get_parameter(Name="/onprem-migration/source/ca-cert")["Parameter"]["Value"]
    except ssm.exceptions.ParameterNotFound:
        raise SystemExit("古いサーバーの証明書がまだありません。先に古いサーバーで prepare-source.sh を動かしてください")
    for name, text in (("old-server-ca.crt", source), ("rds-ca.crt", download(RDS_CA_URL))):
        if "PRIVATE KEY" in text or "BEGIN CERTIFICATE" not in text:
            raise SystemExit(f"{name} の中身が、証明書ではありません。取り込みをやめました")
        (folder / name).write_text(text.replace("\r\n", "\n").strip() + "\n", encoding="ascii", newline="\n")
        print(f"保存しました: {folder / name}")


def download(url):
    with urllib.request.urlopen(url, timeout=20) as response:
        return response.read().decode("ascii")


def find_task(dms):
    return dms.describe_replication_tasks(
        Filters=[{"Name": "replication-task-id", "Values": [NAME]}], WithoutSettings=True)["ReplicationTasks"][0]


def find_target(dms):
    return dms.describe_endpoints(Filters=[{"Name": "endpoint-id", "Values": [f"{NAME}-target"]}])["Endpoints"][0]


def start_type(task, reload=False):
    """はじめてなら start-replication、フルロードのあとで止まっているなら resume-processing、やり直しなら reload-target"""
    if reload and task["Status"] in ("stopped", "failed"):
        return "reload-target"
    if task["Status"] == "ready":
        return "start-replication"
    if task["Status"] == "stopped":
        return "resume-processing"
    raise SystemExit(f"いまは始められません（状態: {task['Status']}）")


def foreign_keys_off(endpoint):
    """同じ設定が、追加の接続属性と MySQLSettings のどちらに入っていても見つける"""
    places = (endpoint.get("ExtraConnectionAttributes"), (endpoint.get("MySQLSettings") or {}).get("AfterConnectScript"))
    return any("foreign_key_checks=0" in (text or "").lower().replace(" ", "") for text in places)


def set_foreign_keys(dms, on):
    """移行先のエンドポイントの、追加の接続属性を変える。空の文字を渡すと、設定が消える"""
    status = find_task(dms)["Status"]
    if status not in ("ready", "stopped", "failed"):
        raise SystemExit(f"タスクが止まっていないので、変えられません（状態: {status}）")
    dms.modify_endpoint(EndpointArn=find_target(dms)["EndpointArn"], ExtraConnectionAttributes="" if on else KEYS_OFF)
    if foreign_keys_off(find_target(dms)) == on:
        raise SystemExit("設定が変わっていません。コンソールで、移行先のエンドポイントの「追加の接続属性」を見てください")
    print(f"外部キーの確認: {'効いている（CDC 用）' if on else '休んでいる（フルロード用）'}")
    print("次に python tools/dms.py test で、もう一度つながることを確かめてください")
    return 0


def start(dms, reload=False):
    task, keys_off = find_task(dms), foreign_keys_off(find_target(dms))
    kind = start_type(task, reload)
    if kind == "resume-processing" and keys_off:
        raise SystemExit("移行先のエンドポイントに、FOREIGN_KEY_CHECKS=0 が残っています。先に python tools/dms.py keys-on を実行してください")
    if kind != "resume-processing" and not keys_off:
        raise SystemExit("フルロードの前に、外部キーの確認を休ませます。先に python tools/dms.py keys-off を実行してください")
    dms.start_replication_task(ReplicationTaskArn=task["ReplicationTaskArn"], StartReplicationTaskType=kind)
    print(f"始める指示を出しました（{kind}）")
    return 0


def test(dms, outputs, wait=time.sleep):
    """2 つのエンドポイントの接続テストを始めて、結果が出るまで待つ"""
    instance, ok = outputs["ReplicationInstanceArn"], True
    for label, key in (("移行元", "SourceEndpointArn"), ("移行先", "TargetEndpointArn")):
        try:
            dms.test_connection(ReplicationInstanceArn=instance, EndpointArn=outputs[key])
        except ClientError as error:
            if error.response["Error"]["Code"] != "InvalidResourceStateFault":  # もうテスト中
                raise
        for _ in range(60):
            found = dms.describe_connections(Filters=[{"Name": "endpoint-arn", "Values": [outputs[key]]}])["Connections"]
            if found and found[0]["Status"] != "testing":
                break
            wait(5)
        else:
            raise SystemExit(f"{label}: 5 分待っても、結果が出ません。コンソールで見てください")
        good = found[0]["Status"] == "successful"
        print(f"{'○' if good else '×'} {label}: {found[0]['Status']} {found[0].get('LastFailureMessage', '')}".rstrip())
        ok = ok and good
    return 0 if ok else 1


def latency(cloudwatch, task_arn, metric):
    """直近 10 分の、いちばん新しい遅れ（秒）。まだ値がなければ None"""
    now = datetime.datetime.now(datetime.timezone.utc)
    points = cloudwatch.get_metric_statistics(
        Namespace="AWS/DMS", MetricName=metric, StartTime=now - datetime.timedelta(minutes=10), EndTime=now, Period=60,
        Statistics=["Maximum"],
        Dimensions=[{"Name": "ReplicationInstanceIdentifier", "Value": NAME},
                    {"Name": "ReplicationTaskIdentifier", "Value": task_arn.rsplit(":", 1)[-1]}],
    )["Datapoints"]
    return max(points, key=lambda p: p["Timestamp"])["Maximum"] if points else None


def status(dms, cloudwatch):
    task, endpoint = find_task(dms), find_target(dms)
    arn = task["ReplicationTaskArn"]
    print(f"タスク: {task['Status']}  {task.get('StopReason', '')}".rstrip())
    if task.get("LastFailureMessage"):
        print(f"最後の失敗: {task['LastFailureMessage']}")
    print(f"外部キーの確認: {'休んでいる（フルロード用）' if foreign_keys_off(endpoint) else '効いている（CDC 用）'}")
    if task["Status"] == "running":
        for label, metric in (("移行元から読む遅れ", "CDCLatencySource"), ("移行先へ書く遅れ", "CDCLatencyTarget")):
            value = latency(cloudwatch, arn, metric)
            print(f"{label}: {'まだ値がありません' if value is None else f'{value:.0f} 秒'}")
    print(f"\n{'表':<16}{'状態':<22}{'最初の行数':>8}{'追加':>7}{'更新':>7}{'削除':>7}  検証")
    for page in dms.get_paginator("describe_table_statistics").paginate(ReplicationTaskArn=arn):
        for t in sorted(page["TableStatistics"], key=lambda t: t["TableName"]):
            print(f"{t['TableName']:<16}{t['TableState']:<24}{t['FullLoadRows']:>10}{t['Inserts']:>9}{t['Updates']:>9}{t['Deletes']:>9}  {t.get('ValidationState', '')}")
    return 0


def main():
    parser = common.parser(__doc__)
    parser.formatter_class = common.argparse.RawDescriptionHelpFormatter
    parser.add_argument("command", choices=["certs", "test", "start", "status", "stop", "keys-on", "keys-off", "reload"])
    args = parser.parse_args()
    sess = common.session(args.profile)
    if args.command == "certs":
        return save_certs(sess.client("ssm"), CERTS, download)
    outputs, dms = common.outputs(sess, "Dms"), sess.client("dms")
    if args.command == "test":
        return test(dms, outputs)
    if args.command == "status":
        return status(dms, sess.client("cloudwatch"))
    if args.command in ("keys-on", "keys-off"):
        return set_foreign_keys(dms, on=args.command == "keys-on")
    if args.command == "stop":
        task = find_task(dms)
        dms.stop_replication_task(ReplicationTaskArn=task["ReplicationTaskArn"])
        print("止める指示を出しました。status で stopped になるまで待ってください")
        return 0
    return start(dms, reload=args.command == "reload")


if __name__ == "__main__":
    common.guarded(main)
