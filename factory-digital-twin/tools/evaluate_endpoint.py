"""評価データ（tools/data/eval.csv）をエンドポイントに送り、異常スコアの分布からしきい値を決める。

使い方:
    python evaluate_endpoint.py                   # しきい値の候補を計算して表示
    python evaluate_endpoint.py --threshold 2.3   # 指定したしきい値で、見逃し・誤報の割合を表示

考え方:
  RCF は「正解ラベル」を使わずに学習する（教師なし学習）。出てくるのは「どれくらい珍しいか」のスコアだけ。
  そこで、平常データのスコアの「平均 + 3 × 標準偏差」を、異常と判定するしきい値の目安にする。
"""

import argparse
import csv
import json
import statistics
import sys

from common import DATA_DIR, session, stack_outputs

BATCH = 200  # 1 回のリクエストで送る行数（サーバーレス推論のペイロードは 4 MB まで）


def score_rows(runtime, endpoint_name, rows):
    scores = []
    for i in range(0, len(rows), BATCH):
        body = "\n".join(",".join(r) for r in rows[i : i + BATCH])
        res = runtime.invoke_endpoint(
            EndpointName=endpoint_name, ContentType="text/csv", Accept="application/json", Body=body
        )
        scores += [s["score"] for s in json.loads(res["Body"].read())["scores"]]
        print(f"  {min(i + BATCH, len(rows))} / {len(rows)} 行を採点しました", end="\r")
    print()
    return scores


def main():
    parser = argparse.ArgumentParser(description="異常スコアの分布を調べて、しきい値を決めます")
    parser.add_argument("--threshold", type=float, default=None, help="試したいしきい値")
    args = parser.parse_args()

    path = DATA_DIR / "eval.csv"
    if not path.exists():
        sys.exit("tools/data/eval.csv がありません。先に python make_training_data.py を実行してください。")
    with path.open(encoding="utf-8") as f:
        labeled = list(csv.reader(f))

    s = session()
    endpoint_name = stack_outputs(s)["EndpointName"]
    runtime = s.client("sagemaker-runtime")
    print(f"{len(labeled)} 行を {endpoint_name} で採点します（1 回目はコールドスタートで数十秒かかることがあります）")
    scores = score_rows(runtime, endpoint_name, [row[1:] for row in labeled])

    by_label = {}
    for row, score in zip(labeled, scores):
        by_label.setdefault(row[0], []).append(score)

    print()
    print("ラベル    件数    平均     最小     最大")
    for label in ("normal", "drift", "spike"):
        v = by_label.get(label, [])
        if v:
            print(f"{label:8s} {len(v):5d}  {statistics.mean(v):6.3f}  {min(v):6.3f}  {max(v):6.3f}")

    normal = by_label["normal"]
    suggested = statistics.mean(normal) + 3 * statistics.stdev(normal)
    threshold = args.threshold if args.threshold is not None else round(suggested, 2)
    print()
    print(f"平常データの 平均 + 3σ = {suggested:.3f}")
    print(f"しきい値 {threshold} で判定すると:")
    for label in ("normal", "drift", "spike"):
        v = by_label.get(label, [])
        if v:
            rate = sum(1 for x in v if x > threshold) / len(v) * 100
            meaning = "誤報（平常なのに異常と判定）" if label == "normal" else "検知できた割合"
            print(f"  {label:8s}: {rate:5.1f} % … {meaning}")
    print()
    print("このしきい値を使う場合は:")
    print(f"  1. infra/cdk.json の \"anomalyThreshold\" を {threshold} に書き換える")
    print("  2. infra フォルダで npx cdk deploy（アラームと 3D ビューのしきい値が変わる）")
    print("  3. tools フォルダで python set_threshold.py（SiteWise の属性が変わる）")


if __name__ == "__main__":
    main()
