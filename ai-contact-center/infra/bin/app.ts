#!/usr/bin/env node
import 'source-map-support/register';
import { App, Annotations } from 'aws-cdk-lib';
import { AiContactCenterStack } from '../lib/ai-contact-center-stack';

const app = new App();

// 設定は cdk.json の "context" で変えられる（例: npx cdk deploy -c operatorClose=10:00）
const ctx = (key: string) => app.node.tryGetContext(key);
const list = (value: unknown): string[] => {
  if (value === undefined || value === null || value === '') return [];
  if (Array.isArray(value)) return value.map(String);
  return String(value).split(',').map((s) => s.trim()).filter(Boolean); // -c operatorClosedDays=MONDAY,TUESDAY
};

const region = String(ctx('region') ?? 'ap-northeast-1');
const instanceAlias = String(ctx('instanceAlias') ?? 'hoshimame-change-me').trim().toLowerCase();

// インスタンスのエイリアスは「世界で 1 つだけ」の名前（URL の一部になる）。英小文字・数字・ハイフン
if (!/^[a-z0-9]([a-z0-9-]{0,43}[a-z0-9])?$/.test(instanceAlias)) {
  throw new Error(`instanceAlias「${instanceAlias}」は使えません。英小文字・数字・ハイフンで 45 文字以内にしてください（03 章）。`);
}

const stack = new AiContactCenterStack(app, 'AiContactCenterStack', {
  instanceAlias,
  shopName: String(ctx('shopName') ?? '洋食屋 ほしまめ亭'),
  voiceId: String(ctx('voiceId') ?? 'Kazuha'),
  operatorOpen: String(ctx('operatorOpen') ?? '09:00'),
  operatorClose: String(ctx('operatorClose') ?? '21:00'),
  operatorClosedDays: list(ctx('operatorClosedDays')),
  retentionDays: Number(ctx('retentionDays') ?? 30),
  env: { account: process.env.CDK_DEFAULT_ACCOUNT, region },
  description: 'AI contact center for learning (Amazon Connect + Lex V2 + Lambda + DynamoDB + Contact Lens)',
});

if (instanceAlias === 'hoshimame-change-me') {
  Annotations.of(stack).addWarning(
    'instanceAlias が初期値のままです。インスタンスのエイリアスは世界で 1 つだけの名前なので、03 章の手順で自分だけの名前に変えてください。',
  );
}
