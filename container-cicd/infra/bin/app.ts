#!/usr/bin/env node
import 'source-map-support/register';
import { App } from 'aws-cdk-lib';
import { ContainerCicdStack } from '../lib/container-cicd-stack';

const app = new App();

// 設定は cdk.json の "context" で変えられる（例: npx cdk deploy -c bakeTimeMinutes=3）
const ctx = (key: string) => app.node.tryGetContext(key);
const bool = (value: unknown, def: boolean): boolean => {
  if (value === undefined) return def;
  return value === true || String(value).toLowerCase() === 'true';
};
const list = (value: unknown, def: string[]): string[] => {
  if (value === undefined) return def;
  if (Array.isArray(value)) return value.map(String);
  return String(value).split(',').map((s) => s.trim()).filter((s) => s.length > 0);
};

const region = String(ctx('region') ?? 'ap-northeast-1');

new ContainerCicdStack(app, 'ContainerCicdStack', {
  availabilityZones: list(ctx('availabilityZones'), ['ap-northeast-1a', 'ap-northeast-1c']),
  branch: String(ctx('branch') ?? 'main'),
  desiredCount: Number(ctx('desiredCount') ?? 2),
  maxCount: Number(ctx('maxCount') ?? 4),
  cpuTargetPercent: Number(ctx('cpuTargetPercent') ?? 50),
  bakeTimeMinutes: Number(ctx('bakeTimeMinutes') ?? 5),
  testWindowSeconds: Number(ctx('testWindowSeconds') ?? 90),
  dbMaxAcu: Number(ctx('dbMaxAcu') ?? 2),
  containerInsights: bool(ctx('containerInsights'), false),
  env: { account: process.env.CDK_DEFAULT_ACCOUNT, region },
  description: 'Festival food-stall ordering app on ECS Fargate with CodePipeline and ECS native blue/green deployments (for learning)',
});
