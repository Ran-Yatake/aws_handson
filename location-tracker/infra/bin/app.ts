#!/usr/bin/env node
import 'source-map-support/register';
import { App } from 'aws-cdk-lib';
import { LocationTrackerStack } from '../lib/location-tracker-stack';

const app = new App();

// cdk.json の context、または `npx cdk deploy -c alertEmail=you@example.com` で上書きできる
const thingName: string = app.node.tryGetContext('thingName') ?? 'delivery-01';
const alertEmail: string = app.node.tryGetContext('alertEmail') ?? '';

new LocationTrackerStack(app, 'LocationTrackerStack', {
  thingName,
  alertEmail: alertEmail || undefined,
  env: {
    account: process.env.CDK_DEFAULT_ACCOUNT,
    region: process.env.CDK_DEFAULT_REGION,
  },
  description: 'Delivery location tracker (IoT Core -> Amazon Location Service -> EventBridge) for learning',
});
