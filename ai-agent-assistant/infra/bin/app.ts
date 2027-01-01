#!/usr/bin/env node
import 'source-map-support/register';
import { App } from 'aws-cdk-lib';
import { AiAgentAssistantStack } from '../lib/ai-agent-assistant-stack';

const app = new App();

// 設定は cdk.json の "context" か、コマンドの -c で変える
const ctx = (key: string, def: string): string => String(app.node.tryGetContext(key) ?? def);

new AiAgentAssistantStack(app, 'AiAgentAssistantStack', {
  modelId: ctx('modelId', 'jp.anthropic.claude-haiku-5-5'),
  promptVersion: ctx('promptVersion', 'v2'),
  dailyTokens: Number(ctx('dailyTokens', '300000')),
  env: { account: process.env.CDK_DEFAULT_ACCOUNT, region: ctx('region', 'ap-northeast-1') },
  description: 'AI agent for meeting rooms and equipment, with human approval (for learning)',
});
