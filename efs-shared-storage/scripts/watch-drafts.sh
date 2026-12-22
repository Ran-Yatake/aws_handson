#!/bin/bash
# ============================================================
# かもめ新報：共有フォルダの中身を 2 秒ごとに表示する（サーバーの中で実行する）
#   使い方: bash watch-drafts.sh [見るフォルダ]   （既定: /mnt/efs/drafts）
#   止めるとき: Ctrl + C
# もう 1 台のサーバーで書いたファイルが、すぐにここに現れるかを確かめる
# ============================================================
set -uo pipefail

DIR="${1:-/mnt/efs/drafts}"

while true; do
  clear
  echo "=== ${DIR} の中身（$(TZ=Asia/Tokyo date '+%H:%M:%S') 時点・2 秒ごとに更新・Ctrl+C で終了）==="
  ls -lt --time-style='+%H:%M:%S' "${DIR}" 2>&1 | head -n 15
  echo
  echo "--- いちばん新しいファイルの先頭 ---"
  LATEST=$(ls -t "${DIR}" 2>/dev/null | head -n 1)
  if [ -n "${LATEST}" ]; then
    head -n 4 "${DIR}/${LATEST}"
  fi
  sleep 2
done
