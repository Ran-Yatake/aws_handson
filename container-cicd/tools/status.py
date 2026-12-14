"""パイプライン・デプロイ・タスク・アラーム・DB の様子をまとめて見る。

    python status.py              # 全部を 1 回表示する
    python status.py --watch      # 10 秒ごとに表示し直す（Ctrl + C で止める）
    python status.py deploy       # ECS のデプロイ（ブルー/グリーン）だけ
    python status.py pipeline | tasks | alarm | db
"""
import argparse
import datetime as dt
import time

import boto3

from stack_outputs import REGION, get

ecs = boto3.client("ecs", region_name=REGION)
codepipeline = boto3.client("codepipeline", region_name=REGION)
cloudwatch = boto3.client("cloudwatch", region_name=REGION)

DEPLOY_STATUS_JA = {
    "PENDING": "待ち",
    "IN_PROGRESS": "進行中",
    "SUCCESSFUL": "成功",
    "STOPPED": "停止",
    "STOP_REQUESTED": "停止の要求",
    "ROLLBACK_REQUESTED": "ロールバックの要求",
    "ROLLBACK_IN_PROGRESS": "ロールバック中",
    "ROLLBACK_SUCCESSFUL": "ロールバック成功",
    "ROLLBACK_FAILED": "ロールバック失敗",
}


def short_time(value) -> str:
    if not value:
        return "-"
    return value.astimezone().strftime("%H:%M:%S")


def tag_of(image: str) -> str:
    # xxxxxxxxxxxx.dkr.ecr...amazonaws.com/container-cicd-app:1a2b3c4-b5 → 1a2b3c4-b5
    return image.rsplit(":", 1)[-1] if ":" in image.rsplit("/", 1)[-1] else image


def show_pipeline() -> None:
    name = get("PipelineName")
    print(f"■ パイプライン（{name}）")
    state = codepipeline.get_pipeline_state(name=name)
    stages = []
    for s in state.get("stageStates", []):
        status = s.get("latestExecution", {}).get("status", "-")
        stages.append(f"{s['stageName']}={status}")
    print("  ステージ: " + " → ".join(stages))
    res = codepipeline.list_pipeline_executions(pipelineName=name, maxResults=3)
    for e in res.get("pipelineExecutionSummaries", []):
        rev = (e.get("sourceRevisions") or [{}])[0]
        summary = (rev.get("revisionSummary") or "").splitlines()[0][:40] if rev.get("revisionSummary") else ""
        commit = (rev.get("revisionId") or "")[:7]
        print(f"  {short_time(e.get('startTime'))}  {e['status']:<11} {commit}  {summary}")


def revision_images(arns: list[str]) -> dict:
    if not arns:
        return {}
    res = ecs.describe_service_revisions(serviceRevisionArns=arns)
    out = {}
    for r in res.get("serviceRevisions", []):
        images = [tag_of(c.get("image", "")) for c in r.get("containerImages", [])]
        out[r["serviceRevisionArn"]] = ",".join(images) or "-"
    return out


def show_deploy() -> None:
    cluster, service = get("ClusterName"), get("ServiceName")
    print(f"■ ECS のデプロイ（{service}）")
    res = ecs.list_service_deployments(cluster=cluster, service=service, maxResults=3)
    arns = [d["serviceDeploymentArn"] for d in res.get("serviceDeployments", [])]
    if not arns:
        print("  まだデプロイがありません")
        return
    details = ecs.describe_service_deployments(serviceDeploymentArns=arns).get("serviceDeployments", [])
    details.sort(key=lambda d: d.get("createdAt") or dt.datetime.min.replace(tzinfo=dt.timezone.utc), reverse=True)
    rev_arns = []
    for d in details:
        rev_arns += [r["arn"] for r in d.get("sourceServiceRevisions", [])]
        if d.get("targetServiceRevision"):
            rev_arns.append(d["targetServiceRevision"]["arn"])
    images = revision_images(sorted(set(rev_arns)))

    for d in details:
        status = d.get("status", "-")
        target = d.get("targetServiceRevision") or {}
        sources = d.get("sourceServiceRevisions") or []
        src = ",".join(images.get(s["arn"], "-") for s in sources) or "(なし)"
        print(f"  {short_time(d.get('createdAt'))}  {DEPLOY_STATUS_JA.get(status, status)}（{status}）")
        print(f"      ブルー（今まで）: {src}  →  グリーン（新しい版）: {images.get(target.get('arn'), '-')}")
        stage = d.get("lifecycleStage")
        if stage:
            print(f"      ライフサイクルのステージ: {stage}")
        if target:
            weights = ""
            if target.get("requestedTestTrafficWeight") is not None:
                weights += f"  テストの重み {target['requestedTestTrafficWeight']:g}%"
            if target.get("requestedProductionTrafficWeight") is not None:
                weights += f"  本番の重み {target['requestedProductionTrafficWeight']:g}%"
            print(
                f"      グリーンのタスク: 実行中 {target.get('runningTaskCount', 0)} / 必要 {target.get('requestedTaskCount', 0)}{weights}"
            )
        alarms = d.get("alarms") or {}
        if alarms.get("triggeredAlarmNames"):
            print(f"      ★ 鳴ったアラーム: {', '.join(alarms['triggeredAlarmNames'])}")
        cb = d.get("deploymentCircuitBreaker") or {}
        if cb.get("status") == "TRIGGERED":
            print(f"      ★ サーキットブレーカーが作動（失敗したタスク {cb.get('failureCount')} / しきい値 {cb.get('threshold')}）")
        rollback = d.get("rollback") or {}
        if rollback:
            print(f"      ★ ロールバック: {rollback.get('reason', '')}")
        if d.get("statusReason"):
            print(f"      理由: {d['statusReason'][:160]}")


def show_tasks() -> None:
    cluster, service = get("ClusterName"), get("ServiceName")
    print("■ 動いているタスク")
    arns = ecs.list_tasks(cluster=cluster, serviceName=service).get("taskArns", [])
    if not arns:
        print("  なし")
        return
    tasks = ecs.describe_tasks(cluster=cluster, tasks=arns).get("tasks", [])
    for t in sorted(tasks, key=lambda x: x.get("startedAt") or x.get("createdAt")):
        c = t["containers"][0]
        print(
            f"  {t['taskArn'].rsplit('/', 1)[-1][:8]}  {t.get('availabilityZone', '-'):<16} "
            f"{t.get('lastStatus', '-'):<9} health={t.get('healthStatus', '-'):<8} "
            f"image={tag_of(c.get('image', ''))}  started={short_time(t.get('startedAt'))}"
        )


def show_alarm() -> None:
    name = get("AlarmName")
    res = cloudwatch.describe_alarms(AlarmNames=[name]).get("MetricAlarms", [])
    state = res[0]["StateValue"] if res else "-"
    print(f"■ アラーム {name}: {state}（OK = 正常、ALARM = 5xx が多い）")


def show_db() -> None:
    now = dt.datetime.now(dt.timezone.utc)
    res = cloudwatch.get_metric_statistics(
        Namespace="AWS/RDS",
        MetricName="ServerlessDatabaseCapacity",
        Dimensions=[{"Name": "DBClusterIdentifier", "Value": "container-cicd-db"}],
        StartTime=now - dt.timedelta(minutes=15),
        EndTime=now,
        Period=60,
        Statistics=["Maximum"],
    )
    points = sorted(res.get("Datapoints", []), key=lambda p: p["Timestamp"])
    print("■ Aurora の容量（ACU、直近 15 分。0 = 一時停止中）")
    if not points:
        print("  データがまだありません")
        return
    print("  " + "  ".join(f"{short_time(p['Timestamp'])}={p['Maximum']:g}" for p in points[-8:]))


SECTIONS = {
    "pipeline": show_pipeline,
    "deploy": show_deploy,
    "tasks": show_tasks,
    "alarm": show_alarm,
    "db": show_db,
}


def main() -> None:
    parser = argparse.ArgumentParser(description="パイプライン・デプロイ・タスクの様子を見る")
    parser.add_argument("section", nargs="?", choices=["all", *SECTIONS], default="all")
    parser.add_argument("--watch", action="store_true", help="10 秒ごとに表示し直す")
    args = parser.parse_args()
    names = list(SECTIONS) if args.section == "all" else [args.section]
    while True:
        print(f"===== {dt.datetime.now().strftime('%H:%M:%S')} =====")
        for n in names:
            try:
                SECTIONS[n]()
            except Exception as e:  # noqa: BLE001
                print(f"  （{n} を読めませんでした: {e}）")
        if not args.watch:
            break
        time.sleep(10)


if __name__ == "__main__":
    main()
