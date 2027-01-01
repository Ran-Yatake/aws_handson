"""夜のバッチ：前の日の注文を集計し、倉庫に渡す CSV を書く（cron から動く）

使い方: python -m asagiri.nightly [YYYY-MM-DD]
"""
import csv
import datetime
import os
import sys

from . import config, db, store


def run(day, conf):
    if config.is_readonly(conf):
        print("引っ越しの作業中（readonly）なので、何もしません")
        return None
    with db.transaction(db.connect(conf["db"])) as cur:
        count, amount = store.summarize(cur, day)
    folder = conf["app"]["export_dir"]
    os.makedirs(folder, exist_ok=True)
    # 名前に時刻を入れて、毎回ちがうファイルにする（同じ名前への上書きをしない）
    path = os.path.join(folder, f"summary-{day:%Y%m%d}-{store.now():%H%M%S}.csv")
    with open(path, "x", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["date", "orders", "amount"])
        writer.writerow([day.isoformat(), count, amount])
    print(f"{day} の注文 {count} 件、{amount:,} 円を集計しました: {path}")
    return path


if __name__ == "__main__":
    target = datetime.date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else datetime.date.today() - datetime.timedelta(days=1)
    run(target, config.load())
