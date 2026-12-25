#!/bin/bash
# やまびこキャンプ場（架空）の確認用サーバー：dig を打つ場所と、小さな Web サーバーを兼ねる
dnf install -y httpd bind-utils
cat > /var/www/html/index.html <<'HTML'
<!DOCTYPE html>
<html lang="ja">
<head><meta charset="UTF-8"><title>やまびこキャンプ場</title></head>
<body><h1>やまびこキャンプ場（VPC の中のサイト）</h1><p>この教材のための架空のキャンプ場です。</p></body>
</html>
HTML
systemctl enable --now httpd
