#!/usr/bin/env node
import 'source-map-support/register';
import * as cdk from 'aws-cdk-lib';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';

// 05 章の実験用。中のデータは、消えてよいものだけにしてください
const app = new cdk.App();
const stack = new cdk.Stack(app, 'MikazukiLabReplace', {
  env: { account: process.env.CDK_DEFAULT_ACCOUNT, region: 'ap-northeast-1' },
  description: 'CDK basics lab: update types and logical IDs',
});

// ★ 05 章では、この表の書き方を少しずつ変えて、何が起きるかを見ます
const table = new dynamodb.TableV2(stack, 'MemoTable', {
  partitionKey: { name: 'bookId', type: dynamodb.AttributeType.STRING },
  removalPolicy: cdk.RemovalPolicy.DESTROY,
});

new cdk.CfnOutput(stack, 'BooksTableName', { value: table.tableName });
cdk.Tags.of(app).add('Project', 'cdk-basics');
