#!/usr/bin/env node
import 'source-map-support/register';
import { App } from 'aws-cdk-lib';
import { CloudwatchMonitoringStack } from '../lib/cloudwatch-monitoring-stack';

const app = new App();

// 設定は cdk.json の "context" で変えられる（例: npx cdk deploy -c alertEmail=you@example.com）
const ctx = (key: string) => app.node.tryGetContext(key);
const bool = (value: unknown, def: boolean): boolean => {
  if (value === undefined) return def;
  return value === true || String(value).toLowerCase() === 'true';
};

const region = String(ctx('region') ?? 'ap-northeast-1');
// アカウント ID はコードに書かない（デプロイ時に、使っている認証情報のアカウントが入る）
const account = process.env.CDK_DEFAULT_ACCOUNT;

new CloudwatchMonitoringStack(app, 'CloudwatchMonitoringStack', {
  // AZ は fromLookup で調べず、名前で指定する（認証情報なしでも synth できるように）
  availabilityZone: String(ctx('availabilityZone') ?? `${region}a`),
  instanceType: String(ctx('instanceType') ?? 't3.micro'),
  alertEmail: String(ctx('alertEmail') ?? ''),
  detailedMonitoring: bool(ctx('detailedMonitoring'), true),
  createCanary: bool(ctx('createCanary'), false),
  canaryRuntime: String(ctx('canaryRuntime') ?? 'syn-nodejs-puppeteer-19.0'),
  env: { account, region },
  description: 'Yunoka onsen navi: CloudWatch metrics, logs, alarms and dashboard (beginner hands-on, for learning)',
});
