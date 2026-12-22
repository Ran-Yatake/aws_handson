#!/usr/bin/env node
import 'source-map-support/register';
import { App } from 'aws-cdk-lib';
import { AlbAutoscalingStack } from '../lib/alb-autoscaling-stack';

const app = new App();

// 設定は cdk.json の "context" で変えられる（例: npx cdk deploy -c enableAccessLogs=true）
const ctx = (key: string) => app.node.tryGetContext(key);
const bool = (value: unknown, def: boolean): boolean => {
  if (value === undefined) return def;
  return value === true || String(value).toLowerCase() === 'true';
};
const list = (value: unknown, def: string[]): string[] => {
  if (Array.isArray(value)) return value.map(String);
  if (typeof value === 'string' && value.length > 0) return value.split(',').map((s) => s.trim());
  return def;
};

const region = String(ctx('region') ?? 'ap-northeast-1');

new AlbAutoscalingStack(app, 'AlbAutoscalingStack', {
  availabilityZones: list(ctx('availabilityZones'), [`${region}a`, `${region}c`]),
  instanceType: String(ctx('instanceType') ?? 't3.micro'),
  minCapacity: Number(ctx('minCapacity') ?? 2),
  maxCapacity: Number(ctx('maxCapacity') ?? 4),
  cpuTargetPercent: Number(ctx('cpuTargetPercent') ?? 50),
  enablePathRouting: bool(ctx('enablePathRouting'), true),
  enableAccessLogs: bool(ctx('enableAccessLogs'), false),
  // アカウントは CLI の設定から自動で決まる（AZ は cdk.json で名前を指定するので、認証情報なしでも synth できる）
  env: { account: process.env.CDK_DEFAULT_ACCOUNT, region },
  description: 'Hikaridai Fes ticket site: ALB + Auto Scaling across 2 AZs (for learning)',
});
