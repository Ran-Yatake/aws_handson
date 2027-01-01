// CDK のスタックのテスト。できあがるテンプレートを調べる（AWS にはつながない）
import * as assert from 'node:assert/strict';
import { test } from 'node:test';
import { App } from 'aws-cdk-lib';
import { Match, Template } from 'aws-cdk-lib/assertions';
import { ShopStack } from '../lib/shop-stack';

const build = (envName: 'staging' | 'production') =>
  Template.fromStack(
    new ShopStack(new App(), `KujiraShop-${envName}`, { envName, qualifier: 'test', version: 'abc1234' }),
  );
const staging = build('staging');
const production = build('production');

test('バケットは公開しない', () => {
  production.hasResourceProperties('AWS::S3::Bucket', {
    PublicAccessBlockConfiguration: {
      BlockPublicAcls: true,
      BlockPublicPolicy: true,
      IgnorePublicAcls: true,
      RestrictPublicBuckets: true,
    },
  });
});

test('関数 URL は、署名なしでは呼べない', () => {
  production.allResourcesProperties('AWS::Lambda::Url', { AuthType: 'AWS_IAM' });
});

test('版の番号が、関数に渡る', () => {
  production.hasResourceProperties('AWS::Lambda::Function', {
    FunctionName: 'kujira-shop-production-menu',
    Environment: { Variables: Match.objectLike({ APP_VERSION: 'abc1234' }) },
  });
});

test('検証環境だけ、検索サイトに載せないヘッダーを付ける', () => {
  const noindex = { ResponseHeadersPolicyConfig: { CustomHeadersConfig: Match.anyValue() } };
  staging.resourcePropertiesCountIs('AWS::CloudFront::ResponseHeadersPolicy', noindex, 1);
  production.resourcePropertiesCountIs('AWS::CloudFront::ResponseHeadersPolicy', noindex, 0);
});

test('検証環境と本番環境は、同じ種類のものを同じ数だけ作る', () => {
  const count = (template: Template) => {
    const types: Record<string, number> = {};
    for (const resource of Object.values(template.toJSON().Resources) as { Type: string }[]) {
      types[resource.Type] = (types[resource.Type] ?? 0) + 1;
    }
    return types;
  };
  assert.deepEqual(count(staging), count(production));
});
