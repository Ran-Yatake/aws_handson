#!/usr/bin/env node
import 'source-map-support/register';
import { App } from 'aws-cdk-lib';
import { SecurityAutoRemediationStack } from '../lib/security-auto-remediation-stack';
import { GlobalEventsStack } from '../lib/global-events-stack';

const app = new App();

// 設定は cdk.json の "context" で変えられる（例: npx cdk deploy --all -c enableGuardDuty=false）
// ★ enableGuardDuty / enableConfigRecorder / enableSecurityHub は、02 章の tools/preflight.py の推奨値に合わせること
const ctx = (key: string) => app.node.tryGetContext(key);
const bool = (value: unknown, def: boolean): boolean => {
  if (value === undefined) return def;
  return value === true || String(value).toLowerCase() === 'true';
};

const region = String(ctx('region') ?? 'ap-northeast-1');
const account = process.env.CDK_DEFAULT_ACCOUNT;

new SecurityAutoRemediationStack(app, 'SecurityAutoRemediationStack', {
  availabilityZone: String(ctx('availabilityZone') ?? `${region}a`),
  notifyEmail: String(ctx('notifyEmail') ?? ''),
  enableGuardDuty: bool(ctx('enableGuardDuty'), true),
  enableConfigRecorder: bool(ctx('enableConfigRecorder'), true),
  enableSecurityHub: bool(ctx('enableSecurityHub'), true),
  createDummyInstance: bool(ctx('createDummyInstance'), true),
  dryRun: bool(ctx('dryRun'), true),
  approvalTimeoutMinutes: Number(ctx('approvalTimeoutMinutes') ?? 60),
  env: { account, region },
  description: 'Security monitoring and auto-remediation drill: Config, GuardDuty, Security Hub, EventBridge, Lambda, Step Functions (for learning)',
});

// ⑯ IAM・サインインのイベントは us-east-1 の EventBridge に届くので、東京へ転送する小さなスタック
if (bool(ctx('forwardGlobalEvents'), true)) {
  new GlobalEventsStack(app, 'SecurityAutoRemediationGlobalStack', {
    targetRegion: region,
    env: { account, region: 'us-east-1' },
    description: 'Forward IAM / sign-in events from us-east-1 to the drill region (for learning)',
  });
}
