#!/usr/bin/env node
import 'source-map-support/register';
import { App } from 'aws-cdk-lib';
import { ServerlessApiBasicsStack } from '../lib/serverless-api-basics-stack';

const app = new App();

// 設定は cdk.json の "context" で変えられる（例: npx cdk deploy -c throttleRateLimit=1）
const ctx = (key: string) => app.node.tryGetContext(key);
const num = (value: unknown, def: number): number => {
  const n = Number(value);
  return value === undefined || Number.isNaN(n) ? def : n;
};

const region = String(ctx('region') ?? 'ap-northeast-1');
// アカウント ID はコードに書かない（デプロイ時に、使っている認証情報のアカウントが入る）
const account = process.env.CDK_DEFAULT_ACCOUNT;

new ServerlessApiBasicsStack(app, 'ServerlessApiBasicsStack', {
  clubName: String(ctx('clubName') ?? 'そらいろクラブ'),
  allowedOrigins: String(ctx('allowedOrigins') ?? 'http://localhost:8000')
    .split(',')
    .map((s) => s.trim())
    .filter((s) => s.length > 0),
  lambdaMemoryMb: num(ctx('lambdaMemoryMb'), 256),
  lambdaTimeoutSeconds: num(ctx('lambdaTimeoutSeconds'), 10),
  throttleRateLimit: num(ctx('throttleRateLimit'), 10),
  throttleBurstLimit: num(ctx('throttleBurstLimit'), 5),
  env: { account, region },
  description: 'Sorairo Club notice board API with Lambda, API Gateway (HTTP API) and DynamoDB (beginner hands-on, for learning)',
});
