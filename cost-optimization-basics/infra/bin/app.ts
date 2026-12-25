#!/usr/bin/env node
import 'source-map-support/register';
import { App } from 'aws-cdk-lib';
import { CostOptimizationBasicsStack } from '../lib/cost-optimization-basics-stack';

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

new CostOptimizationBasicsStack(app, 'CostOptimizationBasicsStack', {
  availabilityZone: String(ctx('availabilityZone') ?? `${region}a`),
  notifyEmail: String(ctx('notifyEmail') ?? '').trim(),
  monthlyBudgetUsd: Number(ctx('monthlyBudgetUsd') ?? 5),
  createDemoInstance: bool(ctx('createDemoInstance'), true),
  stopHour: Number(ctx('stopHour') ?? 20),
  startHour: Number(ctx('startHour') ?? 8),
  env: { account, region },
  description: 'Hayabusa cost optimization basics: budget, EC2 stop schedule, gp3/Graviton, S3 lifecycle (beginner hands-on, for learning)',
});
