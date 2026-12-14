#!/usr/bin/env node
import 'source-map-support/register';
import { App } from 'aws-cdk-lib';
import { ManualQaStack } from '../lib/manual-qa-stack';

const app = new App();

// 設定は cdk.json の "context" で変えられる（例: npx cdk deploy -c chunkMaxTokens=500）
const ctx = (key: string) => app.node.tryGetContext(key);
const json = (value: unknown) => (typeof value === 'string' ? JSON.parse(value) : value);

new ManualQaStack(app, 'ManualQaStack', {
  generationModelId: String(ctx('generationModelId') ?? 'jp.anthropic.claude-haiku-5-5'),
  generationAdditionalFields: json(ctx('generationAdditionalFields') ?? {}) as Record<string, unknown>,
  embeddingModelId: String(ctx('embeddingModelId') ?? 'amazon.titan-embed-text-v2:0'),
  embeddingDimensions: Number(ctx('embeddingDimensions') ?? 1024),
  chunkMaxTokens: Number(ctx('chunkMaxTokens') ?? 300),
  chunkOverlapPercentage: Number(ctx('chunkOverlapPercentage') ?? 20),
  numberOfResults: Number(ctx('numberOfResults') ?? 5),
  guardrailProfileId: String(ctx('guardrailProfileId') ?? 'apac.guardrail.v1:0'),
  appGuardrailVersion: String(ctx('appGuardrailVersion') ?? 'DRAFT'),
  env: {
    account: process.env.CDK_DEFAULT_ACCOUNT,
    // jp. の推論プロファイルは東京・大阪からしか使えないため、リージョンは東京に固定している
    region: String(ctx('region') ?? 'ap-northeast-1'),
  },
  description: 'Manual Q&A assistant (S3 -> Bedrock Knowledge Bases + S3 Vectors -> Converse + Guardrails) for learning',
});
