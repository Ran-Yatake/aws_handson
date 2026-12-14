#!/usr/bin/env node
import 'source-map-support/register';
import { App } from 'aws-cdk-lib';
import { ChaosDrillStack } from '../lib/chaos-drill-stack';

const app = new App();

// 設定は cdk.json の "context" で変えられる（例: npx cdk deploy -c tasksPerService=2）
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

new ChaosDrillStack(app, 'ChaosDrillStack', {
  availabilityZones: list(ctx('availabilityZones'), ['ap-northeast-1a', 'ap-northeast-1c']),
  tasksPerService: Number(ctx('tasksPerService') ?? 1),
  autoScaling: bool(ctx('autoScaling'), false),
  maxTasks: Number(ctx('maxTasks') ?? 4),
  notifyEmail: String(ctx('notifyEmail') ?? ''),
  containerInsights: bool(ctx('containerInsights'), false),
  env: { account: process.env.CDK_DEFAULT_ACCOUNT, region },
  description: 'Chaos engineering drill: 3 microservices on ECS Fargate with Application Signals and AWS FIS (for learning)',
});
