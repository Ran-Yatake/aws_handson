#!/bin/bash
# ============================================================
# かもめ新報：記事の下書きファイルを書くスクリプト（サーバーの中で実行する）
#   使い方: bash write-draft.sh <書き込み先のフォルダ> [記事の見出し]
#   例:     bash write-draft.sh /mnt/efs/drafts "しおかぜ港に大型客船が初入港"
# ファイル名は「日時_サーバーの AZ.txt」。どのサーバーが書いたかが分かるようにしている
# ============================================================
set -euo pipefail

DIR="${1:?書き込み先のフォルダを指定してください（例: /mnt/efs/drafts）}"
TITLE="${2:-しおかぜ港に大型客船が初入港}"

# インスタンスメタデータ（IMDSv2）から、自分の AZ とインスタンス ID を読む
TOKEN=$(curl -sS -X PUT "http://169.254.169.254/latest/api/token" \
  -H "X-aws-ec2-metadata-token-ttl-seconds: 60")
AZ=$(curl -sS -H "X-aws-ec2-metadata-token: ${TOKEN}" \
  http://169.254.169.254/latest/meta-data/placement/availability-zone)
IID=$(curl -sS -H "X-aws-ec2-metadata-token: ${TOKEN}" \
  http://169.254.169.254/latest/meta-data/instance-id)

NOW=$(TZ=Asia/Tokyo date '+%Y%m%d-%H%M%S')
FILE="${DIR}/${NOW}_${AZ}.txt"

cat > "${FILE}" <<EOF
【かもめ新報・下書き】
見出し：${TITLE}
書いた人：$(whoami)
書いたサーバー：${IID}（${AZ}）
書いた時刻：$(TZ=Asia/Tokyo date '+%Y-%m-%d %H:%M:%S')

本文：しおかぜ市の港に、今朝、大型の客船が初めて入港しました。（この記事は架空です）
EOF

echo "書きました: ${FILE}"
ls -l "${FILE}"
