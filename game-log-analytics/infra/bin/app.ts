#!/usr/bin/env node
import 'source-map-support/register';
import { App } from 'aws-cdk-lib';
import { GameLogAnalyticsStack } from '../lib/game-log-analytics-stack';

const app = new App();

// Redshift Serverless を置くサブネットの AZ（3 つ必要）。東京以外で使う場合は cdk.json を書き換える
const availabilityZones: string[] = app.node.tryGetContext('availabilityZones') ?? [
  'ap-northeast-1a',
  'ap-northeast-1c',
  'ap-northeast-1d',
];
// Redshift Serverless のベース容量と最大容量（RPU）。`-c redshiftBaseCapacity=8` で上書きできる
const redshiftBaseCapacity = Number(app.node.tryGetContext('redshiftBaseCapacity') ?? 4);
const redshiftMaxCapacity = Number(app.node.tryGetContext('redshiftMaxCapacity') ?? 8);

new GameLogAnalyticsStack(app, 'GameLogAnalyticsStack', {
  availabilityZones,
  redshiftBaseCapacity,
  redshiftMaxCapacity,
  env: {
    account: process.env.CDK_DEFAULT_ACCOUNT,
    region: process.env.CDK_DEFAULT_REGION ?? 'ap-northeast-1',
  },
  description: 'Game play log analytics (Kinesis -> Managed Flink / Firehose -> S3 -> Redshift Serverless) for learning',
});
