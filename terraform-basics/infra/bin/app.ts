#!/usr/bin/env node
import 'source-map-support/register';
import * as cdk from 'aws-cdk-lib';
import { NoticeBoardStack } from '../lib/notice-board-stack';

const app = new cdk.App();

// Terraform 版の provider "aws" と default_tags に当たるところ
const stack = new NoticeBoardStack(app, 'HinataCdk', {
  env: { account: process.env.CDK_DEFAULT_ACCOUNT, region: 'ap-northeast-1' },
  environment: 'cdk',
  description: 'terraform-basics: notice board (CDK version)',
});
cdk.Tags.of(stack).add('Project', 'terraform-basics');
cdk.Tags.of(stack).add('Environment', 'cdk');
cdk.Tags.of(stack).add('ManagedBy', 'cdk');
