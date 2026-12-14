#!/usr/bin/env node
import 'source-map-support/register';
import { App } from 'aws-cdk-lib';
import { LiveStreamingStack } from '../lib/live-streaming-stack';

const app = new App();

// 設定は cdk.json の "context" で変えられる（例: npx cdk deploy -c channelType=STANDARD）
const ctx = (key: string) => app.node.tryGetContext(key);
const list = (value: unknown, def: string[]): string[] => {
  if (value === undefined) return def;
  if (Array.isArray(value)) return value.map(String);
  // -c ngReplaceWords=ばか,あほ のようにカンマ区切りでも渡せる
  return String(value).split(',').map((s) => s.trim()).filter((s) => s.length > 0);
};

const region = String(ctx('region') ?? 'ap-northeast-1');

new LiveStreamingStack(app, 'LiveStreamingStack', {
  channelType: String(ctx('channelType') ?? 'BASIC'),
  latencyMode: String(ctx('latencyMode') ?? 'LOW'),
  notifyEmail: String(ctx('notifyEmail') ?? ''),
  ngReplaceWords: list(ctx('ngReplaceWords'), ['ばか', 'あほ', 'へたくそ']),
  initialPoints: Number(ctx('initialPoints') ?? 3000),
  metadataBatchSeconds: Number(ctx('metadataBatchSeconds') ?? 3),
  recordingReconnectWindowSeconds: Number(ctx('recordingReconnectWindowSeconds') ?? 30),
  maxArchiveMinutes: Number(ctx('maxArchiveMinutes') ?? 30),
  env: { account: process.env.CDK_DEFAULT_ACCOUNT, region },
  description: 'Live streaming with chat for learning (Amazon IVS low-latency + IVS Chat + Timed Metadata + MediaConvert archive)',
});
