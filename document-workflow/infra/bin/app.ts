#!/usr/bin/env node
import 'source-map-support/register';
import { App, Annotations } from 'aws-cdk-lib';
import { DocumentWorkflowStack } from '../lib/document-workflow-stack';

const app = new App();

// 設定は cdk.json の "context" で変えられる（例: npx cdk deploy -c reviewTimeoutMinutes=3）
const ctx = (key: string) => app.node.tryGetContext(key);
const bool = (value: unknown, def: boolean): boolean =>
  value === undefined ? def : value === true || String(value).toLowerCase() === 'true';
const json = (value: unknown, def: Record<string, unknown>): Record<string, unknown> => {
  if (value === undefined) return def;
  if (typeof value === 'object' && value !== null) return value as Record<string, unknown>;
  return JSON.parse(String(value)); // -c modelAdditionalFields='{}' のように文字列でも渡せる
};

const region = String(ctx('region') ?? 'ap-northeast-1');
const reviewerKey = String(ctx('reviewerKey') ?? '');

const stack = new DocumentWorkflowStack(app, 'DocumentWorkflowStack', {
  modelId: String(ctx('modelId') ?? 'jp.anthropic.claude-haiku-5-5'),
  modelAdditionalFields: json(ctx('modelAdditionalFields'), { thinking: { type: 'disabled' } }),
  senderEmail: String(ctx('senderEmail') ?? '').trim(),
  reviewerEmail: String(ctx('reviewerEmail') ?? '').trim(),
  createEmailIdentities: bool(ctx('createEmailIdentities'), true),
  reviewerKey,
  maxUploadMB: Number(ctx('maxUploadMB') ?? 3),
  reviewTimeoutMinutes: Number(ctx('reviewTimeoutMinutes') ?? 120),
  retentionDays: Number(ctx('retentionDays') ?? 30),
  reviewPageUrl: String(ctx('reviewPageUrl') ?? 'http://localhost:8000/review.html'),
  env: { account: process.env.CDK_DEFAULT_ACCOUNT, region },
  description: 'Expense document workflow (Textract + Bedrock + Step Functions human review + SES) for learning',
});

if (!reviewerKey) {
  Annotations.of(stack).addWarning(
    'reviewerKey が空です。確認者の API（承認 / 差し戻し）を、URL を知っている人ならだれでも呼べます。03 章の手順で合言葉を設定してください。',
  );
}
