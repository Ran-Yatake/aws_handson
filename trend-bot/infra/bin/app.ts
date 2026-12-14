#!/usr/bin/env node
import 'source-map-support/register';
import * as fs from 'fs';
import * as path from 'path';
import { App } from 'aws-cdk-lib';
import { TrendBotStack, SourceConfig } from '../lib/trend-bot-stack';

const app = new App();

// 収集するデータソースは infra/sources.json で設定する
const sources: SourceConfig[] = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'sources.json'), 'utf-8'));
// 収集の間隔（分）。`npx cdk deploy -c collectEveryMinutes=30` で上書きできる
const collectEveryMinutes = Number(app.node.tryGetContext('collectEveryMinutes') ?? 15);

new TrendBotStack(app, 'TrendBotStack', {
  sources,
  collectEveryMinutes,
  env: {
    account: process.env.CDK_DEFAULT_ACCOUNT,
    region: process.env.CDK_DEFAULT_REGION,
  },
  description: 'SNS trend analysis bot (Scheduler -> Kinesis -> Comprehend -> OpenSearch) for learning',
});
