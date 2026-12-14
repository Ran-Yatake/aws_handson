#!/usr/bin/env node
import 'source-map-support/register';
import { App } from 'aws-cdk-lib';
import { ImagePipelineStack } from '../lib/image-pipeline-stack';

const app = new App();

// 設定は cdk.json の "context" で変えられる（例: npx cdk deploy -c reviewTimeoutMinutes=3）
const ctx = (key: string) => app.node.tryGetContext(key);
const list = (value: unknown, def: string[]): string[] => {
  if (value === undefined) return def;
  if (Array.isArray(value)) return value.map(String);
  // -c defaultReviewLabels=Text,Poster のようにカンマ区切りでも渡せる
  return String(value).split(',').map((s) => s.trim()).filter((s) => s.length > 0);
};

const region = String(ctx('region') ?? 'ap-northeast-1');

new ImagePipelineStack(app, 'ImagePipelineStack', {
  adminEmail: String(ctx('adminEmail') ?? ''),
  maxUploadMB: Number(ctx('maxUploadMB') ?? 5),
  maxPixels: Number(ctx('maxPixels') ?? 25000000),
  reviewTimeoutMinutes: Number(ctx('reviewTimeoutMinutes') ?? 60),
  defaultReviewThreshold: Number(ctx('defaultReviewThreshold') ?? 50),
  defaultRejectThreshold: Number(ctx('defaultRejectThreshold') ?? 90),
  defaultReviewLabels: list(ctx('defaultReviewLabels'), ['Text']),
  pillowLayerDir: String(ctx('pillowLayerDir') ?? '../layers/pillow'),
  env: { account: process.env.CDK_DEFAULT_ACCOUNT, region },
  description: 'Photo gallery with an async image pipeline (S3 presigned POST + EventBridge + Step Functions + Rekognition + SNS/SQS) for learning',
});
