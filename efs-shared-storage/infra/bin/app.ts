#!/usr/bin/env node
import 'source-map-support/register';
import { App } from 'aws-cdk-lib';
import { EfsSharedStorageStack } from '../lib/efs-shared-storage-stack';

const app = new App();

// 設定は cdk.json の "context" で変えられる（例: npx cdk deploy -c createEbsVolume=false）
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
// アカウント ID はコードに書かない（デプロイ時に、使っている認証情報のアカウントが入る）
const account = process.env.CDK_DEFAULT_ACCOUNT;

// AZ は fromLookup で調べず、名前で指定する（認証情報なしでも synth できるように）
const availabilityZones = list(ctx('availabilityZones'), [`${region}a`, `${region}c`]);
if (availabilityZones.length !== 2) {
  throw new Error('availabilityZones には AZ を 2 つ指定してください（例: ["ap-northeast-1a","ap-northeast-1c"]）');
}

new EfsSharedStorageStack(app, 'EfsSharedStorageStack', {
  availabilityZones,
  instanceType: String(ctx('instanceType') ?? 't3.micro'),
  createEbsVolume: bool(ctx('createEbsVolume'), true),
  createAccessPoint: bool(ctx('createAccessPoint'), true),
  env: { account, region },
  description: 'Kamome Shimpo shared drafts: EBS vs EFS vs S3 (beginner hands-on, for learning)',
});
