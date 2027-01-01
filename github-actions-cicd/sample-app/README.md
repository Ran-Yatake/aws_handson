# くじら坂ジェラート

架空のジェラート店のサイトと、今日のおすすめを返す小さな API です。
AWS のハンズオン教材「GitHub Actions で自動デプロイしよう」で使います。

| 場所 | 中身 |
|---|---|
| `site/` | サイトの HTML・CSS・JavaScript（S3 に置き、CloudFront で配る） |
| `lambda/menu/` | API（Lambda の関数。Node.js） |
| `lib/shop-stack.ts` | AWS の構成（CDK）。検証環境と本番環境で同じものを使う |
| `test/` | テスト |
| `scripts/` | ワークフローから呼ぶスクリプト |
| `.github/workflows/` | GitHub Actions のワークフロー |

## 手元で確かめる

```bash
npm ci
npm run typecheck
npm test
npx cdk synth --quiet
```

お店・商品・値段は、すべて架空のものです。
