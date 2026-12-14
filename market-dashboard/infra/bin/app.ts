#!/usr/bin/env node
import 'source-map-support/register';
import * as fs from 'fs';
import * as path from 'path';
import { App } from 'aws-cdk-lib';
import { MarketDashboardStack } from '../lib/market-dashboard-stack';

const app = new App();

// Flink のコネクタ（JAR）が flink/lib/ にあるか確認する。
// 無いままデプロイすると、Flink アプリが起動に失敗するため（02 章でダウンロードする）
const jar = path.join(__dirname, '..', '..', 'flink', 'lib', 'flink-sql-connector-aws-kinesis-streams-5.1.0-1.20.jar');
if (!fs.existsSync(jar) && app.node.tryGetContext('skipJarCheck') !== 'true') {
  throw new Error(
    `Flink のコネクタが見つかりません: ${jar}\n` +
      'tools フォルダで `python download_connector.py` を実行してから、もう一度試してください（02 章）。',
  );
}

// 設定値は cdk.json の context で変えられる（例: `npx cdk deploy -c spikeThresholdPct=2`）
const num = (key: string, fallback: number) => Number(app.node.tryGetContext(key) ?? fallback);

new MarketDashboardStack(app, 'MarketDashboardStack', {
  spikeThresholdPct: num('spikeThresholdPct', 3),
  maWindowSeconds: num('maWindowSeconds', 20),
  maSlideSeconds: num('maSlideSeconds', 2),
  env: {
    account: process.env.CDK_DEFAULT_ACCOUNT,
    region: process.env.CDK_DEFAULT_REGION,
  },
  description: 'Pseudo market dashboard (Kinesis -> Managed Flink -> DynamoDB / AppSync Events) for learning',
});
