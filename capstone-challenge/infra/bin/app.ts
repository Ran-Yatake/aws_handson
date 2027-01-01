#!/usr/bin/env node
import 'source-map-support/register';
import { App } from 'aws-cdk-lib';
import { CapstoneChallengeStack } from '../lib/capstone-challenge-stack';

const app = new App();

// 設定は cdk.json の "context" で変えられる（例: npx cdk deploy -c notifyEmail=you@example.com）
const ctx = (key: string) => app.node.tryGetContext(key);

new CapstoneChallengeStack(app, 'CapstoneChallengeStack', {
  notifyEmail: String(ctx('notifyEmail') ?? '').trim(),
  throttleRate: Number(ctx('throttleRate') ?? 20),
  throttleBurst: Number(ctx('throttleBurst') ?? 20),
  // アカウント ID はコードに書かない（デプロイ時に、使っている認証情報のアカウントが入る）
  env: { account: process.env.CDK_DEFAULT_ACCOUNT, region: String(ctx('region') ?? 'ap-northeast-1') },
  description: 'Hotaru civic hall seat reservation (capstone model answer A, for learning)',
});
