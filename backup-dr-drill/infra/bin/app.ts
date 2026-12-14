#!/usr/bin/env node
import 'source-map-support/register';
import { App } from 'aws-cdk-lib';
import { PrimaryStack } from '../lib/primary-stack';
import { DrStack } from '../lib/dr-stack';
import { DnsStack } from '../lib/dns-stack';

const app = new App();

// 設定は cdk.json の "context" で変えられる
const ctx = (key: string) => app.node.tryGetContext(key);
const str = (key: string, def: string) => String(ctx(key) ?? def).trim();
const num = (key: string, def: number) => Number(ctx(key) ?? def);

const project = 'backup-dr-drill';
const primaryRegion = str('primaryRegion', 'ap-northeast-1');
const drRegion = str('drRegion', 'ap-northeast-3');
// 認証情報があればそのアカウント、なければ未定（環境に依存しないスタックとして synth できる）
const account = process.env.CDK_DEFAULT_ACCOUNT;

// 大阪（DR）を先に作る：東京のレプリケーション・バックアップのコピーの「受け取り先」になるため
const dr = new DrStack(app, 'BackupDrDrillDrStack', {
  project,
  env: { account, region: drRegion },
  description: 'Minamo backup/DR drill: DR site in Osaka (vault, replica bucket, standby API) - for learning',
});

const primary = new PrimaryStack(app, 'BackupDrDrillPrimaryStack', {
  project,
  drRegion,
  backupRetentionDays: num('backupRetentionDays', 3),
  copyRetentionDays: num('copyRetentionDays', 3),
  pitrRecoveryDays: num('pitrRecoveryDays', 7),
  env: { account, region: primaryRegion },
  description: 'Minamo backup/DR drill: primary site in Tokyo (API, DynamoDB, S3, AWS Backup) - for learning',
});
// 参照（値の受け渡し）はせず、作る順番だけを決める
primary.addStackDependency(dr);

// 07 章：cdk.json に 2 つのホスト名を書いたときだけ、切り替えのしくみを作る
const primaryApiHost = str('primaryApiHost', '');
const drApiHost = str('drApiHost', '');
if (primaryApiHost && drApiHost) {
  const dns = new DnsStack(app, 'BackupDrDrillDnsStack', {
    project,
    primaryApiHost,
    drApiHost,
    availabilityZone: str('dnsAvailabilityZone', `${drRegion}a`),
    zoneName: str('drillZoneName', 'minamo-drill.internal'),
    healthCheckIntervalSeconds: num('healthCheckIntervalSeconds', 30),
    env: { account, region: drRegion },
    description: 'Minamo backup/DR drill: Route 53 health check and failover records (private hosted zone) - for learning',
  });
  dns.addStackDependency(primary);
}
