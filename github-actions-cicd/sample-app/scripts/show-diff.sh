#!/usr/bin/env bash
# いま AWS にあるテンプレートと、cdk.out のテンプレートの違いを表示する
# 使い方: bash scripts/show-diff.sh staging
set -euo pipefail

env_name="${1:?環境の名前（staging か production）を指定してください}"
stack="KujiraShop-${env_name}"
summary="${GITHUB_STEP_SUMMARY:-/dev/null}"

# いまのテンプレートを読む（このロールにできるのは、これだけ）
if ! aws cloudformation get-template --stack-name "$stack" --template-stage Original \
  --query TemplateBody --output json >deployed.json 2>get-template.err; then
  if grep -q 'does not exist' get-template.err; then
    echo "${stack} は、まだありません。すべて新しく作られます。"
    echo '{}' >deployed.json
  else
    cat get-template.err >&2
    exit 1
  fi
fi

# --template を付けると、AWS につながずに、ファイルどうしを比べる
npx cdk diff "$stack" --app cdk.out --template deployed.json --no-color 2>&1 | tee diff.txt

{
  echo "### ${stack} の差分"
  echo
  echo '~~~~text'
  head -c 60000 diff.txt
  echo
  echo '~~~~'
} >>"$summary"
