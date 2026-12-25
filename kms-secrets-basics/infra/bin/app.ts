#!/usr/bin/env node
import 'source-map-support/register';
import { App } from 'aws-cdk-lib';
import { KmsSecretsBasicsStack } from '../lib/kms-secrets-basics-stack';

const app = new App();

// 設定は cdk.json の "context" で変えられる（例: npx cdk deploy -c secretRotationDays=7）
const num = (key: string, def: number): number => Number(app.node.tryGetContext(key) ?? def);

const region = String(app.node.tryGetContext('region') ?? 'ap-northeast-1');
// アカウント ID はコードに書かない（デプロイ時に、使っている認証情報のアカウントが入る）
const account = process.env.CDK_DEFAULT_ACCOUNT;

new KmsSecretsBasicsStack(app, 'KmsSecretsBasicsStack', {
  keyPendingDays: num('keyPendingDays', 7),
  keyRotationDays: num('keyRotationDays', 365),
  secretRotationDays: num('secretRotationDays', 30),
  env: { account, region },
  description: 'Aoba dental clinic encryption and secrets with KMS and Secrets Manager (beginner hands-on, for learning)',
});
