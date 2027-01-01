#!/usr/bin/env node
import 'source-map-support/register';
import * as cdk from 'aws-cdk-lib';
import * as ssm from 'aws-cdk-lib/aws-ssm';

// 08 章の実験用。わざと失敗させて、ロールバックを見ます（料金はかかりません）
const app = new cdk.App();
const stack = new cdk.Stack(app, 'MikazukiLabRollback', {
  env: { account: process.env.CDK_DEFAULT_ACCOUNT, region: 'ap-northeast-1' },
  description: 'CDK basics lab: failure and rollback',
});

// ★ 08 章では、この 2 つの値を変えます
const GREETING = 'hello-v1';
const LIMIT = '10';

const greeting = new ssm.StringParameter(stack, 'Greeting', { stringValue: GREETING });

// L1 を使うのは、CDK の事前の検査を通り抜けて、AWS の側で失敗させるため
const limit = new ssm.CfnParameter(stack, 'Limit', {
  type: 'String',
  value: LIMIT,
  allowedPattern: '^[0-9]+$', // 数字だけを許す
});
limit.node.addDependency(greeting); // 必ず Greeting の後に更新する

new cdk.CfnOutput(stack, 'GreetingName', { value: greeting.parameterName });
cdk.Tags.of(app).add('Project', 'cdk-basics');
