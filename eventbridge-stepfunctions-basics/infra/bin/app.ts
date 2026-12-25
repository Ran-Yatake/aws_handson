#!/usr/bin/env node
import 'source-map-support/register';
import { App } from 'aws-cdk-lib';
import { EventBridgeStepFunctionsBasicsStack } from '../lib/eventbridge-stepfunctions-basics-stack';

const app = new App();

// 設定は cdk.json の "context" で変えられる（例: npx cdk deploy -c approverEmail=you@example.com）
const ctx = (key: string) => app.node.tryGetContext(key);
const bool = (value: unknown, def: boolean): boolean => {
  if (value === undefined) return def;
  return value === true || String(value).toLowerCase() === 'true';
};

const region = String(ctx('region') ?? 'ap-northeast-1');
// アカウント ID はコードに書かない（デプロイ時に、使っている認証情報のアカウントが入る）
const account = process.env.CDK_DEFAULT_ACCOUNT;

new EventBridgeStepFunctionsBasicsStack(app, 'EventBridgeStepFunctionsBasicsStack', {
  approverEmail: String(ctx('approverEmail') ?? '').trim(),
  scheduleEnabled: bool(ctx('scheduleEnabled'), false),
  env: { account, region },
  description: 'Komorebi cleaning service workflow with EventBridge and Step Functions (beginner hands-on, for learning)',
});
