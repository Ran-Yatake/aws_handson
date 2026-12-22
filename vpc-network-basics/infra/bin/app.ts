#!/usr/bin/env node
import 'source-map-support/register';
import { App } from 'aws-cdk-lib';
import { VpcNetworkBasicsStack } from '../lib/vpc-network-basics-stack';

const app = new App();

// 設定は cdk.json の "context" で変えられる（例: npx cdk deploy -c enableNat=true）
const ctx = (key: string) => app.node.tryGetContext(key);
const bool = (value: unknown, def: boolean): boolean => {
  if (value === undefined) return def;
  return value === true || String(value).toLowerCase() === 'true';
};

const region = String(ctx('region') ?? 'ap-northeast-1');
const account = process.env.CDK_DEFAULT_ACCOUNT;

new VpcNetworkBasicsStack(app, 'VpcNetworkBasicsStack', {
  // fromLookup を使わないように、AZ は名前で指定する（cdk.json）
  availabilityZones: (ctx('availabilityZones') as string[] | undefined) ?? [`${region}a`, `${region}c`],
  vpcCidr: String(ctx('vpcCidr') ?? '10.0.0.0/16'),
  // ★ NAT ゲートウェイは時間課金。既定は false（作らない）。試すときだけ -c enableNat=true
  enableNat: bool(ctx('enableNat'), false),
  env: { account, region },
  description: 'Midorino library network: VPC, public/private subnets, endpoints, optional NAT gateway (for learning)',
});
