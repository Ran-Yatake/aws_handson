"""シミュレーターと同じモデルで「平常運転」のデータを作り、学習用に S3 にアップロードする。

使い方:
    python make_training_data.py              # 6 時間分（5 秒ごと）を作ってアップロード
    python make_training_data.py --hours 12   # 12 時間分
    python make_training_data.py --no-upload  # ファイルを作るだけ（S3 には送らない）

作られるファイル（tools/data/）:
    train.csv … 学習用。平常データの特徴量（標準化した 温度,振動,電流）だけ。ラベル（正解）は無い
    eval.csv  … 評価用（06 章）。先頭の列に正解ラベル normal / drift / spike が付いている
"""

import argparse
import csv
import random

from common import DATA_DIR, session, stack_outputs
from factory_model import DRIFT_SECONDS, EquipmentModel, load_factory, to_features

DT = 5.0  # シミュレーターの既定の送信間隔と同じ


def make_train(factory, hours, rng):
    rows = []
    steps = int(hours * 3600 / DT)
    for spec in factory["equipment"]:
        model = EquipmentModel(spec, rng)
        for _ in range(steps):
            rows.append(to_features(model.step(DT), spec))
    rng.shuffle(rows)  # 設備ごとの並びを崩しておく
    return rows


def make_eval(factory, rng):
    """評価用: 平常 / drift（摩耗の後半）/ spike をラベル付きで作る。"""
    rows = []
    for spec in factory["equipment"]:
        model = EquipmentModel(spec, rng)
        for _ in range(400):  # 平常
            rows.append(["normal", *to_features(model.step(DT), spec)])
        for _ in range(20):  # spike を 20 回
            model.start_spike()
            rows.append(["spike", *to_features(model.step(DT), spec)])
            model.reset()
            for _ in range(5):
                model.step(DT)
        model.start_drift()  # drift: 最初の半分は「まだ平常に近い」ので、後半だけを評価に使う
        for i in range(int(DRIFT_SECONDS * 1.5 / DT)):
            reading = model.step(DT)
            if i * DT >= DRIFT_SECONDS / 2:
                rows.append(["drift", *to_features(reading, spec)])
        model.reset()
    return rows


def write_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        for row in rows:
            writer.writerow([v if isinstance(v, str) else f"{v:.4f}" for v in row])


def main():
    parser = argparse.ArgumentParser(description="学習データを作って S3 にアップロードします")
    parser.add_argument("--hours", type=float, default=6, help="作る平常データの長さ（時間、既定: 6）")
    parser.add_argument("--seed", type=int, default=42, help="乱数の種（同じ値なら同じデータになる）")
    parser.add_argument("--no-upload", action="store_true", help="S3 にアップロードしない")
    args = parser.parse_args()

    rng = random.Random(args.seed)
    factory = load_factory()

    train = make_train(factory, args.hours, rng)
    evaluation = make_eval(factory, rng)
    write_csv(DATA_DIR / "train.csv", train)
    write_csv(DATA_DIR / "eval.csv", evaluation)
    print(f"学習データ: {len(train)} 行 → tools/data/train.csv")
    print(f"評価データ: {len(evaluation)} 行 → tools/data/eval.csv")
    print("学習データの先頭 3 行（標準化した 温度, 振動, 電流）:")
    for row in train[:3]:
        print("  " + ", ".join(f"{v:+.2f}" for v in row))

    if args.no_upload:
        return
    s = session()
    bucket = stack_outputs(s)["MlBucketName"]
    key = "rcf/train/train.csv"
    s.client("s3").upload_file(str(DATA_DIR / "train.csv"), bucket, key)
    print(f"アップロードしました: s3://{bucket}/{key}")
    print("次は: python train_model.py")


if __name__ == "__main__":
    main()
