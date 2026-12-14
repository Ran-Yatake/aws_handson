#!/usr/bin/env node
import 'source-map-support/register';
import { App } from 'aws-cdk-lib';
import { GameMatchmakingStack } from '../lib/game-matchmaking-stack';

const app = new App();

// 設定は cdk.json の "context" で変えられる（例: npx cdk deploy -c ruleSetVersion=2）
const ctx = (key: string) => app.node.tryGetContext(key);
const list = (value: unknown) => (typeof value === 'string' ? value.split(',').map((s) => s.trim()) : (value as string[]));

new GameMatchmakingStack(app, 'GameMatchmakingStack', {
  // AZ は固定値で渡す（アカウントへの問い合わせ＝lookup をしないので、cdk.context.json が増えない）
  availabilityZones: list(ctx('availabilityZones') ?? ['ap-northeast-1a', 'ap-northeast-1c']),
  customLocationName: String(ctx('customLocationName') ?? 'custom-game-matchmaking-pc'),
  ruleSetFile: String(ctx('ruleSetFile') ?? 'rulesets/starpick-rules.json'),
  ruleSetVersion: Number(ctx('ruleSetVersion') ?? 1),
  matchmakingTimeoutSeconds: Number(ctx('matchmakingTimeoutSeconds') ?? 120),
  queueTimeoutSeconds: Number(ctx('queueTimeoutSeconds') ?? 60),
  valkeyMajorVersion: String(ctx('valkeyMajorVersion') ?? '8'),
  cacheMaxDataGb: Number(ctx('cacheMaxDataGb') ?? 1),
  cacheMaxEcpuPerSecond: Number(ctx('cacheMaxEcpuPerSecond') ?? 1000),
  env: {
    account: process.env.CDK_DEFAULT_ACCOUNT,
    region: String(ctx('region') ?? 'ap-northeast-1'),
  },
  description: 'Online matchmaking & leaderboard (Cognito -> API GW -> Lambda -> GameLift Servers FlexMatch / Anywhere, DynamoDB, ElastiCache Serverless for Valkey) for learning',
});
