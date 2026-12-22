#!/bin/bash
# ============================================================
# サーバーの中で負荷をかける学習用スクリプト（Session Manager で接続して実行する）
#   user data で /usr/local/bin/yunoka-load として入る。使い方:
#     yunoka-load cpu 5       # CPU を 5 分間 100% 近くにする（最大 15 分）
#     yunoka-load mem 3       # メモリを約 400 MiB、3 分間使う（最大 15 分）
#     yunoka-load disk        # 2 GiB のファイルを作り、ディスク使用率を上げる
#     yunoka-load clean       # disk で作ったファイルを消す
#   ※ 決められた時間がたつと自動で止まる。すぐ止めたいときは Ctrl+C
# ============================================================
set -eu

mode="${1:-}"
minutes="${2:-5}"
# 管理者の権限（sudo）は不要。数字以外・大きすぎる値は使わない（止め忘れ防止）
case "$minutes" in ''|*[!0-9]*) minutes=5 ;; esac
if [ "$minutes" -gt 15 ]; then minutes=15; fi
if [ "$minutes" -lt 1 ]; then minutes=1; fi
seconds=$((minutes * 60))
bigfile=/var/tmp/yunoka-bigfile

case "$mode" in
  cpu)
    cores=$(nproc)
    echo "CPU に ${minutes} 分間、負荷をかけます（${cores} コア分）"
    for _ in $(seq "$cores"); do
      timeout "$seconds" sh -c 'while :; do :; done' &
    done
    wait || true
    echo "CPU の負荷を止めました"
    ;;
  mem)
    echo "メモリを約 400 MiB、${minutes} 分間使います"
    # python3 は Amazon Linux 2023 に最初から入っている
    python3 -c "import time; b = bytearray(400 * 1024 * 1024); time.sleep(${seconds})"
    echo "メモリを解放しました"
    ;;
  disk)
    echo "${bigfile} に 2 GiB のファイルを作ります（終わったら clean で消してください）"
    fallocate -l 2G "$bigfile"
    df -h /
    ;;
  clean)
    rm -f "$bigfile"
    echo "${bigfile} を消しました"
    df -h /
    ;;
  *)
    echo "使い方: yunoka-load {cpu|mem|disk|clean} [分]" >&2
    exit 1
    ;;
esac
