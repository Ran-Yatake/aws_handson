#!/usr/bin/env bash
# 前に本番へ出した実行かどうかを確かめる（release.yml から呼ぶ）
# 環境変数: RUN_ID（人が入力した番号）、GITHUB_REPOSITORY、GH_TOKEN
set -euo pipefail

fail() { echo "✗ $1" >&2; exit 1; }

# ★ 人が入力した値は、形を確かめてから使う
[[ "${RUN_ID:-}" =~ ^[0-9]{1,20}$ ]] || fail "実行の番号は、数字だけで入力してください"

run="$(gh api "repos/${GITHUB_REPOSITORY}/actions/runs/${RUN_ID}")" || fail "実行 ${RUN_ID} が見つかりません"
field() { jq -r "$1" <<<"$run"; }

# プルリクエストなど、ほかの実行が作った成果物を本番へ出さないための確認
workflow_path="$(field .path)"
[[ "${workflow_path%@*}" == ".github/workflows/deploy.yml" ]] || fail "deploy.yml の実行ではありません: ${workflow_path}"
[[ "$(field .event)" == "push" ]] || fail "push で始まった実行ではありません"
[[ "$(field .head_branch)" == "main" ]] || fail "main の実行ではありません"

# filter=all … やり直したことのある実行では、前の回の結果も見る
released="$(gh api "repos/${GITHUB_REPOSITORY}/actions/runs/${RUN_ID}/jobs?filter=all&per_page=100" \
  --jq '[.jobs[] | select(.name == "deploy-production" and .conclusion == "success")] | length')"
[[ "$released" -ge 1 ]] || fail "この実行は、本番へ出したことがありません"

version="$(field .head_sha)"
echo "version=${version}" >>"${GITHUB_OUTPUT:-/dev/null}"
echo "✓ 実行 ${RUN_ID} は、本番へ出したことのある版です: ${version}"
