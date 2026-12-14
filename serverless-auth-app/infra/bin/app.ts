#!/usr/bin/env node
import 'source-map-support/register';
import { App } from 'aws-cdk-lib';
import { WafStack } from '../lib/waf-stack';
import { ServerlessAuthAppStack } from '../lib/serverless-auth-app-stack';

const app = new App();

// 設定は cdk.json の "context" で変えられる（例: npx cdk deploy --all -c mfa=REQUIRED）
const ctx = (key: string) => app.node.tryGetContext(key);
const bool = (value: unknown, def: boolean) => (value === undefined ? def : String(value) === 'true');

const region = String(ctx('region') ?? 'ap-northeast-1');
const account = process.env.CDK_DEFAULT_ACCOUNT;
const enableWaf = bool(ctx('enableWaf'), true);

// CloudFront に付ける WAF は、必ず us-east-1（バージニア北部）に作る決まり
const waf = enableWaf
  ? new WafStack(app, 'ServerlessAuthWafStack', {
      rateLimitPerMinute: Number(ctx('rateLimitPerMinute') ?? 100),
      env: { account, region: 'us-east-1' },
      crossRegionReferences: true,
      description: 'WAF web ACL for the serverless auth board app (CloudFront scope, us-east-1) for learning',
    })
  : undefined;

new ServerlessAuthAppStack(app, 'ServerlessAuthAppStack', {
  cognitoDomainPrefix: String(ctx('cognitoDomainPrefix') ?? 'board-app-change-me-1234'),
  mfa: String(ctx('mfa') ?? 'OPTIONAL'),
  apiThrottleRate: Number(ctx('apiThrottleRate') ?? 20),
  apiThrottleBurst: Number(ctx('apiThrottleBurst') ?? 40),
  // crossRegionReferences: us-east-1 の WAF の ARN を、東京のスタックから参照できるようにする（SSM パラメータ経由）
  webAclArn: waf?.webAclArn,
  env: { account, region },
  crossRegionReferences: true,
  description: 'Serverless board & task app with auth (CloudFront + S3 + Cognito + API GW JWT + Lambda + DynamoDB) for learning',
});
