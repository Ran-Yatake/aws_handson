#!/usr/bin/env node
import 'source-map-support/register';
import { App } from 'aws-cdk-lib';
import { RdsTwoTierStack } from '../lib/rds-two-tier-stack';

const app = new App();

// 設定は cdk.json の "context" で変えられる（例: npx cdk deploy -c allowedCidr=203.0.113.10/32）
const ctx = (key: string) => app.node.tryGetContext(key);
const bool = (value: unknown, def: boolean): boolean => {
  if (value === undefined) return def;
  return value === true || String(value).toLowerCase() === 'true';
};

const region = String(ctx('region') ?? 'ap-northeast-1');
const azs = ctx('availabilityZones');

new RdsTwoTierStack(app, 'RdsTwoTierStack', {
  availabilityZones: Array.isArray(azs) ? azs.map(String) : [`${region}a`, `${region}c`],
  allowedCidr: String(ctx('allowedCidr') ?? '0.0.0.0/0'),
  snapshotOnDelete: bool(ctx('snapshotOnDelete'), false),
  env: { account: process.env.CDK_DEFAULT_ACCOUNT, region },
  description: 'Hoshizora Coffee two-tier web app: EC2 (public) + RDS for MySQL (private) (for learning)',
});
