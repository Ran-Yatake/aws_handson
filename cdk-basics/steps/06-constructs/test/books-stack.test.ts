import * as cdk from 'aws-cdk-lib';
import { Match, Template } from 'aws-cdk-lib/assertions';
import { BooksStack } from '../lib/books-stack';

// ① アプリを組み立てて、できたテンプレートを取り出す（AWS にはつながない）
const app = new cdk.App();
const stack = new BooksStack(app, 'TestStack');
const template = Template.fromStack(stack);

// ② 決まりごとの検査：表紙のバケットは公開しない
test('表紙のバケットは、公開アクセスを全部止めている', () => {
  template.hasResourceProperties('AWS::S3::Bucket', {
    PublicAccessBlockConfiguration: {
      BlockPublicAcls: true,
      BlockPublicPolicy: true,
      IgnorePublicAcls: true,
      RestrictPublicBuckets: true,
    },
  });
});

// ③ 権限の検査：API の Lambda は、表に書き込めない
test('API の Lambda に、書き込みや削除の権限がない', () => {
  const policies = template.findResources('AWS::IAM::Policy', {
    Properties: { Roles: [{ Ref: Match.stringLikeRegexp('^BookApi') }] },
  });
  const text = JSON.stringify(policies);
  expect(Object.keys(policies)).toHaveLength(1);
  expect(text).toContain('dynamodb:GetItem');
  expect(text).not.toMatch(/dynamodb:(\*|Put|Update|Delete|BatchWrite)/);
  expect(text).not.toMatch(/s3:(\*|Put|Delete)/);
});

// ④ 置き換え事故の検査：データを持つものの論理 ID が変わっていない
test('表とバケットの論理 ID が変わっていない', () => {
  expect(Object.keys(template.findResources('AWS::DynamoDB::GlobalTable'))).toEqual(['Books8C439C90']);
  expect(Object.keys(template.findResources('AWS::S3::Bucket'))).toEqual(['Covers71886580']);
});

// ⑤ 数の検査：ルートは 4 つで、全部 GET
test('ルートは 4 つで、全部 GET', () => {
  const routes = Object.values(template.findResources('AWS::ApiGatewayV2::Route'));
  const keys = routes.map((route) => route.Properties.RouteKey as string).sort();
  expect(keys).toEqual(['GET /', 'GET /books', 'GET /books/{bookId}', 'GET /recommend']);
});
