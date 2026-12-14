#!/usr/bin/env node
import 'source-map-support/register';
import * as fs from 'fs';
import * as path from 'path';
import { App } from 'aws-cdk-lib';
import { FactoryTwinStack, FactoryConfig } from '../lib/factory-twin-stack';

const app = new App();

// 工場・ライン・設備の定義は infra/factory.json で設定する（シミュレーターや学習スクリプトも同じファイルを読む）
const factory: FactoryConfig = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'factory.json'), 'utf-8'));
// 異常と判定するスコアのしきい値。06 章で求めた値を cdk.json の anomalyThreshold に書いてデプロイする
const anomalyThreshold = Number(app.node.tryGetContext('anomalyThreshold') ?? 2.5);
// 異常の通知を受け取るメールアドレス（任意）。cdk.json の notifyEmail に書く（空なら購読を作らない）
const notifyEmail = String(app.node.tryGetContext('notifyEmail') ?? '');

new FactoryTwinStack(app, 'FactoryTwinStack', {
  factory,
  anomalyThreshold,
  notifyEmail,
  env: {
    account: process.env.CDK_DEFAULT_ACCOUNT,
    region: process.env.CDK_DEFAULT_REGION,
  },
  description: 'Factory line anomaly detection (IoT Core -> SiteWise -> SageMaker RCF -> 3D view) for learning',
});
