#!/usr/bin/env node
import 'source-map-support/register';
import { App } from 'aws-cdk-lib';
import { DynamodbBasicsStack } from '../lib/dynamodb-basics-stack';

const app = new App();

// 設定は cdk.json の "context" で変えられる（例: npx cdk deploy -c pitrDays=1）
const region = String(app.node.tryGetContext('region') ?? 'ap-northeast-1');
const pitrDays = Number(app.node.tryGetContext('pitrDays') ?? 7);

// アカウント ID はコードに書かない（デプロイ時に、使っている認証情報のアカウントが入る）
const account = process.env.CDK_DEFAULT_ACCOUNT;

new DynamodbBasicsStack(app, 'DynamodbBasicsStack', {
  pitrDays,
  env: { account, region },
  description: 'Kotori stationery shop orders on DynamoDB (beginner hands-on, for learning)',
});
