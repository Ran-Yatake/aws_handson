#!/usr/bin/env node
import 'source-map-support/register';
import { App } from 'aws-cdk-lib';
import { IamBasicsStack } from '../lib/iam-basics-stack';

const app = new App();

// 設定は cdk.json の "context" で変えられる（例: npx cdk deploy -c attachBoundaryToDeveloper=true）
const ctx = (key: string) => app.node.tryGetContext(key);
const bool = (key: string) => String(ctx(key) ?? 'false') === 'true';

const region = String(ctx('region') ?? 'ap-northeast-1');
const account = process.env.CDK_DEFAULT_ACCOUNT;

new IamBasicsStack(app, 'IamBasicsStack', {
  requireMfaForSwitchRole: bool('requireMfaForSwitchRole'),
  attachBoundaryToDeveloper: bool('attachBoundaryToDeveloper'),
  env: { account, region },
  description: 'Tsubame design: IAM groups, policies, roles and an S3 bucket (for learning)',
});
