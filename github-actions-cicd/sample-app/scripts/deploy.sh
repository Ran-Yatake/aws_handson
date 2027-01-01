#!/usr/bin/env bash
# できあがっている cdk.out を、指定した環境に出す。使い方: bash scripts/deploy.sh staging
set -euo pipefail

env_name="${1:?環境の名前（staging か production）を指定してください}"
case "$env_name" in
  staging | production) ;;
  *) echo "環境の名前が正しくありません: $env_name" >&2; exit 1 ;;
esac
stack="KujiraShop-${env_name}"

# --app cdk.out … TypeScript を動かし直さず、作ってあるテンプレートをそのまま使う
npx cdk deploy "$stack" --app cdk.out --require-approval never --progress events --outputs-file outputs.json

site_url="$(jq -er --arg stack "$stack" '.[$stack].SiteUrl' outputs.json)"
echo "site-url=${site_url}" >>"${GITHUB_OUTPUT:-/dev/null}"
echo "サイトの URL: ${site_url}"
