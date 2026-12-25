#!/usr/bin/env node
import 'source-map-support/register';
import { App } from 'aws-cdk-lib';
import { PhotoMainStack } from '../lib/photo-main-stack';
import { PhotoReplicaStack } from '../lib/photo-replica-stack';

const app = new App();

// 設定は cdk.json の "context" で変えられる（例: npx cdk deploy --all -c deliveriesExpireDays=60）
const ctx = (key: string) => app.node.tryGetContext(key);
const num = (key: string, def: number): number => {
  const value = Number(ctx(key) ?? def);
  if (!Number.isInteger(value) || value < 1) {
    throw new Error(`${key} は 1 以上の整数で指定してください`);
  }
  return value;
};

const region = String(ctx('region') ?? 'ap-northeast-1');
const replicaRegion = String(ctx('replicaRegion') ?? 'ap-northeast-3');
if (region === replicaRegion) {
  throw new Error('region と replicaRegion には、別々のリージョンを指定してください');
}

// アカウント ID はコードに書かない（デプロイ時に、使っている認証情報のアカウントが入る）
const account = process.env.CDK_DEFAULT_ACCOUNT;

// ① 先に大阪（レプリカ側）、あとから東京（メイン側）
const replica = new PhotoReplicaStack(app, 'S3StorageReplicaStack', {
  env: { account, region: replicaRegion },
  noncurrentExpireDays: num('noncurrentExpireDays', 30),
  description: 'Namioto photo studio: replica bucket in Osaka (beginner hands-on, for learning)',
});

const main = new PhotoMainStack(app, 'S3StorageMainStack', {
  env: { account, region },
  originalsToIaDays: num('originalsToIaDays', 30),
  originalsToDeepArchiveDays: num('originalsToDeepArchiveDays', 180),
  deliveriesExpireDays: num('deliveriesExpireDays', 90),
  noncurrentExpireDays: num('noncurrentExpireDays', 30),
  description: 'Namioto photo studio: versioning, lifecycle, replication, events (beginner hands-on, for learning)',
});
main.addStackDependency(replica);
