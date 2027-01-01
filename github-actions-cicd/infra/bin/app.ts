#!/usr/bin/env node
import 'source-map-support/register';
import { App } from 'aws-cdk-lib';
import { GithubFoundationStack } from '../lib/github-foundation-stack';

const app = new App();

// 設定は cdk.json の "context" で変える（04 章で、自分のリポジトリの値を入れる）
const ctx = (key: string) => app.node.tryGetContext(key);
const bool = (value: unknown, def: boolean): boolean =>
  value === undefined ? def : value === true || String(value).toLowerCase() === 'true';

new GithubFoundationStack(app, 'KujiraGithubFoundation', {
  githubOwner: String(ctx('githubOwner') ?? 'change-me'),
  githubOwnerId: String(ctx('githubOwnerId') ?? '0'),
  githubRepo: String(ctx('githubRepo') ?? 'kujira-gelato'),
  githubRepoId: String(ctx('githubRepoId') ?? '0'),
  createOidcProvider: bool(ctx('createOidcProvider'), true),
  env: { account: process.env.CDK_DEFAULT_ACCOUNT, region: String(ctx('region') ?? 'ap-northeast-1') },
  description: 'OIDC provider and least-privilege roles for GitHub Actions (for learning)',
});
