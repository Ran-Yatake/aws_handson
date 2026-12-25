#!/usr/bin/env node
import 'source-map-support/register';
import { App } from 'aws-cdk-lib';
import { PrivateDnsStack } from '../lib/private-dns-stack';
import { PublicSiteStack } from '../lib/public-site-stack';

const app = new App();

// 設定は cdk.json の "context" で変えられる（例: npx cdk deploy Route53PrivateDnsStack -c greenWeight=50）
const text = (key: string, def = ''): string => String(app.node.tryGetContext(key) ?? def).trim();

const region = text('region', 'ap-northeast-1');
// アカウント ID はコードに書かない（デプロイ時に、使っている認証情報のアカウントが入る）
const account = process.env.CDK_DEFAULT_ACCOUNT;

// ------------------------------------------------------------
// A コース：プライベートホストゾーン（いつも作る。ドメインは不要）
// ------------------------------------------------------------
new PrivateDnsStack(app, 'Route53PrivateDnsStack', {
  availabilityZone: text('availabilityZone', `${region}a`),
  vpcCidr: text('vpcCidr', '10.20.0.0/16'),
  zoneName: text('privateZoneName', 'yamabiko.example.com'),
  greenWeight: Number(text('greenWeight', '10')),
  env: { account, region },
  description: 'Yamabiko campsite: private hosted zone and routing policies (course A, for learning)',
});

// ------------------------------------------------------------
// B コース：自分のドメインの公開ホストゾーン（domainName と hostedZoneId の両方を渡したときだけ作る）
// ------------------------------------------------------------
const domainName = text('domainName').replace(/\.$/, '').toLowerCase();
const hostedZoneId = text('hostedZoneId').replace(/^\/hostedzone\//, '');

if ((domainName === '') !== (hostedZoneId === '')) {
  throw new Error('B コースには domainName と hostedZoneId の両方が必要です（例: -c domainName=example.com -c hostedZoneId=Z0123456789EXAMPLE）');
}

if (domainName !== '') {
  new PublicSiteStack(app, 'Route53PublicSiteStack', {
    domainName,
    hostedZoneId,
    siteHost: text('siteHost', 'camp'),
    // ★ CloudFront 用の証明書は us-east-1 にしか置けないので、このスタックは us-east-1 に作る
    env: { account, region: 'us-east-1' },
    description: 'Yamabiko campsite: S3 + CloudFront with a custom domain and ACM certificate (course B, for learning)',
  });
}
