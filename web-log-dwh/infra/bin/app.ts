#!/usr/bin/env node
import 'source-map-support/register';
import { App } from 'aws-cdk-lib';
import { WebLogDwhStack } from '../lib/web-log-dwh-stack';

const app = new App();

new WebLogDwhStack(app, 'WebLogDwhStack', {
  env: {
    account: process.env.CDK_DEFAULT_ACCOUNT,
    region: process.env.CDK_DEFAULT_REGION,
  },
  description: 'Web access log data lake (Firehose -> S3 Parquet -> Glue -> Athena) vs DWH (Redshift Serverless) for learning',
});
