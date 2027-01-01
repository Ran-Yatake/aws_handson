#!/usr/bin/env node
import 'source-map-support/register';
import { Annotations, App } from 'aws-cdk-lib';
import { LogStack } from '../lib/log-stack';
import { parseTargets, PolicyStack } from '../lib/policy-stack';

const app = new App();
const ctx = (key: string, def: string): string => String(app.node.tryGetContext(key) ?? def);

// アカウント ID はコードに書かない（デプロイするときの認証情報のアカウント = 管理アカウントが入る）
const account = process.env.CDK_DEFAULT_ACCOUNT;
const orgId = ctx('orgId', 'o-exampleorgid');
const targets = (key: string): string[] => parseTargets(key, ctx(key, ''));

// ① 組織のポリシー（Organizations の窓口がある us-east-1 に置く）
new PolicyStack(app, 'SuzukakePolicyStack', {
  env: { account, region: 'us-east-1' },
  description: 'Suzukake Stationery organization policies: SCP, RCP and EC2 policy (hands-on, for learning)',
  orgId,
  baselineTargets: targets('baselineTargets'),
  regionTargets: targets('regionTargets'),
  costTargets: targets('costTargets'),
  createRcp: ctx('createRcp', 'false') === 'true',
  rcpTargets: targets('rcpTargets'),
  createEc2Policy: ctx('createEc2Policy', 'false') === 'true',
  ec2PolicyTargets: targets('ec2PolicyTargets'),
});

// ② 組織の証跡と、ログを集めるバケット（東京）
const logs = new LogStack(app, 'SuzukakeLogStack', {
  env: { account, region: 'ap-northeast-1' },
  description: 'Suzukake Stationery organization trail and central log bucket (hands-on, for learning)',
  orgId,
  logRetentionDays: Number(ctx('logRetentionDays', '90')),
});

if (orgId === 'o-exampleorgid') {
  Annotations.of(logs).addWarningV2(
    'suzukake:orgId',
    'cdk.json の orgId が見本のままです。デプロイの前に、自分の組織の ID（o- で始まる文字列）に変えてください。',
  );
}
