#!/usr/bin/env bash
# 「題名の文字が、命令に変わる」様子を、自分のパソコンの中だけで試す（06 章）
# 外にはつながらず、ファイルも変えません。画面に文字を出すだけです。
set -euo pipefail

# 外の人が付けた、プルリクエストの題名（のつもり）
title='値段を直す"; echo "★ 題名にまぎれた命令が動きました"; echo "'

echo "■ 悪い例：\${{ … }} を run に直接書くと、GitHub が先に文字を置きかえる"
script="title=\"${title}\""
echo "  できあがったスクリプト: ${script}"
echo "  動かした結果:"
bash -c "$script" | sed 's/^/    /'

echo
echo "■ 直した例：環境変数で渡すと、題名は最後まで「ただの文字」"
echo "  できあがったスクリプト: echo \"題名: \$TITLE\""
echo "  動かした結果:"
TITLE="$title" bash -c 'echo "題名: $TITLE"' | sed 's/^/    /'
