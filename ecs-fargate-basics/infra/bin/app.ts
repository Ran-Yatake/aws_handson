#!/usr/bin/env node
import 'source-map-support/register';
import { App } from 'aws-cdk-lib';
import { EcsFargateBasicsStack } from '../lib/ecs-fargate-basics-stack';

const app = new App();

// 設定は cdk.json の "context" で変えられる（例: npx cdk deploy -c season=summer）
const ctx = (key: string) => app.node.tryGetContext(key);

const season = String(ctx('season') ?? 'spring');
if (!['spring', 'summer'].includes(season)) {
  throw new Error(`season は spring か summer にしてください（いまの値: ${season}）`);
}

new EcsFargateBasicsStack(app, 'EcsFargateBasicsStack', {
  availabilityZones: ctx('availabilityZones') ?? ['ap-northeast-1a', 'ap-northeast-1c'],
  season,
  minTasks: Number(ctx('minTasks') ?? 2),
  maxTasks: Number(ctx('maxTasks') ?? 4),
  cpuTargetPercent: Number(ctx('cpuTargetPercent') ?? 50),
  // アカウント ID はコードに書かない（デプロイ時に、使っている認証情報のアカウントが入る）
  env: { account: process.env.CDK_DEFAULT_ACCOUNT, region: String(ctx('region') ?? 'ap-northeast-1') },
  description: 'Mamezo wagashi shop on ECS Fargate behind an ALB (beginner hands-on, for learning)',
});
