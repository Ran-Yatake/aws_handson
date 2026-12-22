#!/usr/bin/env node
import 'source-map-support/register';
import { App } from 'aws-cdk-lib';
import { S3CloudFrontSiteStack } from '../lib/s3-cloudfront-site-stack';

const app = new App();

// 設定は cdk.json の "context" で変えられる（例: npx cdk deploy -c htmlDefaultTtlSeconds=60）
const ctx = (key: string) => app.node.tryGetContext(key);

const region = String(ctx('region') ?? 'ap-northeast-1');
const account = process.env.CDK_DEFAULT_ACCOUNT;

new S3CloudFrontSiteStack(app, 'S3CloudFrontSiteStack', {
  priceClass: String(ctx('priceClass') ?? 'PriceClass_200'),
  htmlDefaultTtlSeconds: Number(ctx('htmlDefaultTtlSeconds') ?? 300),
  // （任意）独自ドメイン：両方を入れたときだけ使う。証明書は us-east-1 の ACM で作ったもの
  customDomainName: String(ctx('customDomainName') ?? ''),
  certificateArn: String(ctx('certificateArn') ?? ''),
  env: { account, region },
  description: 'Hidamari photo club gallery: S3 (private) + CloudFront (OAC) static site (for learning)',
});
