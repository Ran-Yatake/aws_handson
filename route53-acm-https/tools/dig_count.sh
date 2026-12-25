#!/bin/bash
# 同じ名前を何度も dig して、返ってきた答えの回数を数える（VPC の中の EC2 で実行する）
# 使い方: bash dig_count.sh 名前 [回数] [間隔の秒数]
#   例:  bash dig_count.sh new.yamabiko.example.com 50 1.5
name="$1"
count="${2:-50}"
interval="${3:-1.5}"   # レコードの TTL（1 秒）より長くして、キャッシュの答えを数えないようにする
if [ -z "$name" ]; then
  echo "使い方: bash dig_count.sh 名前 [回数] [間隔の秒数]"
  exit 1
fi
echo "$name を $count 回調べます（間隔 $interval 秒）..."
for _ in $(seq "$count"); do
  answer=$(dig +short "$name" A | sort | tr '\n' ' ')
  echo "${answer:-答えなし}"
  sleep "$interval"
done | sort | uniq -c | sort -rn
