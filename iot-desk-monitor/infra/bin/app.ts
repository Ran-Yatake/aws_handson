#!/usr/bin/env node
import 'source-map-support/register';
import { App } from 'aws-cdk-lib';
import { DeskMonitorStack } from '../lib/desk-monitor-stack';

const app = new App();

// cdk.json の context、または `npx cdk deploy -c alertEmail=you@example.com` で上書きできる
const thingName: string = app.node.tryGetContext('thingName') ?? 'desk-01';
const alertEmail: string = app.node.tryGetContext('alertEmail') ?? '';

new DeskMonitorStack(app, 'DeskMonitorStack', {
  thingName,
  alertEmail: alertEmail || undefined,
  env: {
    account: process.env.CDK_DEFAULT_ACCOUNT,
    region: process.env.CDK_DEFAULT_REGION,
  },
  description: 'Desk environment monitor (IoT Core -> Kinesis -> Lambda -> DynamoDB) for learning',
});
