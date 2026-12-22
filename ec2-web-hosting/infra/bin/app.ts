#!/usr/bin/env node
import 'source-map-support/register';
import { App } from 'aws-cdk-lib';
import { Ec2WebHostingStack } from '../lib/ec2-web-hosting-stack';

const app = new App();

// 設定は cdk.json の "context" で変えられる（例: npx cdk deploy -c useElasticIp=true）
const ctx = (key: string) => app.node.tryGetContext(key);
const bool = (value: unknown, def: boolean): boolean => {
  if (value === undefined) return def;
  return value === true || String(value).toLowerCase() === 'true';
};

const region = String(ctx('region') ?? 'ap-northeast-1');
// アカウント ID はコードに書かない（デプロイ時に、使っている認証情報のアカウントが入る）
const account = process.env.CDK_DEFAULT_ACCOUNT;

new Ec2WebHostingStack(app, 'Ec2WebHostingStack', {
  // AZ は fromLookup で調べず、名前で指定する（認証情報なしでも synth できるように）
  availabilityZone: String(ctx('availabilityZone') ?? `${region}a`),
  instanceType: String(ctx('instanceType') ?? 't3.micro'),
  useElasticIp: bool(ctx('useElasticIp'), false),
  createCpuAlarm: bool(ctx('createCpuAlarm'), true),
  env: { account, region },
  description: 'Komugido bakery website on a single EC2 instance (beginner hands-on, for learning)',
});
