#!/usr/bin/env node
import 'source-map-support/register';
import * as fs from 'fs';
import * as path from 'path';
import { App } from 'aws-cdk-lib';
import { AwsStack } from '../lib/aws-stack';
import { DmsStack } from '../lib/dms-stack';
import { DnsStack } from '../lib/dns-stack';
import { NetworkStack } from '../lib/network-stack';
import { OldServerStack } from '../lib/old-server-stack';

const app = new App();
const ctx = (key: string): string => String(app.node.tryGetContext(key) ?? '');
const common = { env: { account: process.env.CDK_DEFAULT_ACCOUNT, region: 'ap-northeast-1' } };
const describe = (what: string) => `Asagiri Mokko on-premises migration hands-on: ${what}`;

// ① 土台：「社内」と AWS の 2 つの VPC、2 つをつなぐ線、社内の DNS、社員のパソコン役
const network = new NetworkStack(app, 'OnpremMigrationNetwork', { ...common, description: describe('two VPCs and office PC') });

// ② 引っ越し元：古いサーバー。ほかのスタックから参照されないので、これだけを先に消せる
new OldServerStack(app, 'OnpremMigrationOldServer', { ...common, description: describe('old server'), network });

// ③ orders.asagiri.internal の行き先。切り替えは、この 1 行だけのスタックをデプロイし直す
const orders = ctx('orders');
if (orders !== 'old' && orders !== 'new') throw new Error(`orders は old か new にしてください（いまの値: ${orders}）`);
new DnsStack(app, 'OnpremMigrationDns', { ...common, description: describe('service name'), zone: network.zone, orders });

// ④ 引っ越し先：RDS・S3・新しいアプリのサーバー
const aws = new AwsStack(app, 'OnpremMigrationAws', {
  ...common,
  description: describe('target environment'),
  network,
  createDmsRoles: ctx('createDmsRoles') !== 'false',
});

// ⑤ 運ぶ道具：DMS。2 つの CA 証明書がそろうまで、スタックを作らない（06 章）
const certDir = path.resolve(__dirname, '..', ctx('certDir'));
const [sourceCa, targetCa] = ['old-server-ca.crt', 'rds-ca.crt'].map((name) => path.join(certDir, name));
if (fs.existsSync(sourceCa) && fs.existsSync(targetCa)) {
  new DmsStack(app, 'OnpremMigrationDms', {
    ...common,
    description: describe('DMS'),
    network,
    target: aws,
    sourceCaPem: fs.readFileSync(sourceCa, 'utf-8'),
    targetCaPem: fs.readFileSync(targetCa, 'utf-8'),
  });
} else {
  console.error('（CA の証明書がまだないので、DMS のスタックは出てきません。06 章で作ります）');
}
