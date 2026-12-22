#!/usr/bin/env node
import 'source-map-support/register';
import { App } from 'aws-cdk-lib';
import { SqsSnsDecouplingStack } from '../lib/sqs-sns-decoupling-stack';

const app = new App();

// 設定は cdk.json の "context" で変えられる（例: npx cdk deploy -c notifyEmail=you@example.com）
const ctx = (key: string) => app.node.tryGetContext(key);
const bool = (value: unknown, def: boolean): boolean => {
  if (value === undefined) return def;
  return value === true || String(value).toLowerCase() === 'true';
};

const region = String(ctx('region') ?? 'ap-northeast-1');
// アカウント ID はコードに書かない（デプロイ時に、使っている認証情報のアカウントが入る）
const account = process.env.CDK_DEFAULT_ACCOUNT;

new SqsSnsDecouplingStack(app, 'SqsSnsDecouplingStack', {
  notifyEmail: String(ctx('notifyEmail') ?? '').trim(),
  highValueAmount: Number(ctx('highValueAmount') ?? 5000),
  createFifoQueue: bool(ctx('createFifoQueue'), false),
  env: { account, region },
  description: 'Shioridou bookstore order processing with SQS and SNS (beginner hands-on, for learning)',
});
