#!/usr/bin/env node
import 'source-map-support/register';
import { App } from 'aws-cdk-lib';
import { ShopStack } from '../lib/shop-stack';

const app = new App();

// 版の番号。ワークフローが、コミットの ID を渡す（例: npx cdk synth -c version=1a2b3c4）
const version = String(app.node.tryGetContext('version') ?? 'local');

// ★ 1 回の synth で、検証環境と本番環境の両方のテンプレートができる
//    env（アカウント ID）を書かないので、成果物にアカウント ID が入らない
new ShopStack(app, 'KujiraShop-staging', {
  envName: 'staging',
  qualifier: 'kjstg',
  version,
  description: 'Kujira-zaka Gelato (staging)',
});

new ShopStack(app, 'KujiraShop-production', {
  envName: 'production',
  qualifier: 'kjprd',
  version,
  description: 'Kujira-zaka Gelato (production)',
});
