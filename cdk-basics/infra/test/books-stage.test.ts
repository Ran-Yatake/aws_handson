import * as cdk from 'aws-cdk-lib';
import { Match, Template } from 'aws-cdk-lib/assertions';
import { BooksStage } from '../lib/books-stage';
import { devConfig, EnvConfig, prodConfig } from '../lib/env-config';

// ① 環境を 1 つ組み立てて、2 つのテンプレートを取り出す
function build(config: EnvConfig) {
  const stage = new BooksStage(new cdk.App(), 'Test', { config });
  return {
    data: Template.fromStack(stage.node.findChild('Data') as cdk.Stack),
    api: Template.fromStack(stage.node.findChild('Api') as cdk.Stack),
    dataStack: stage.node.findChild('Data') as cdk.Stack,
  };
}
const dev = build(devConfig);
const prod = build(prodConfig);

// ② どの環境でも守る決まり
describe.each([
  ['開発用', dev],
  ['本番用', prod],
])('%s：共通の決まり', (_name, built) => {
  test('表紙のバケットは、公開アクセスを全部止めている', () => {
    built.data.hasResourceProperties('AWS::S3::Bucket', {
      PublicAccessBlockConfiguration: {
        BlockPublicAcls: true,
        BlockPublicPolicy: true,
        IgnorePublicAcls: true,
        RestrictPublicBuckets: true,
      },
    });
  });

  test('API の Lambda に、書き込みや削除の権限がない', () => {
    const text = JSON.stringify(built.api.findResources('AWS::IAM::Policy'));
    expect(text).toContain('dynamodb:GetItem');
    expect(text).not.toMatch(/dynamodb:(\*|Put|Update|Delete|BatchWrite)/);
    expect(text).not.toMatch(/s3:(\*|Put|Delete)/);
  });

  test('表とバケットの論理 ID が変わっていない', () => {
    expect(Object.keys(built.data.findResources('AWS::DynamoDB::GlobalTable'))).toEqual(['Books8C439C90']);
    expect(Object.keys(built.data.findResources('AWS::S3::Bucket'))).toEqual(['Covers71886580']);
  });

  test('片付けのときに探せるように、タグが付いている', () => {
    built.api.hasResourceProperties('AWS::ApiGatewayV2::Api', {
      Tags: Match.objectLike({ Project: 'cdk-basics' }),
    });
  });
});

// ③ 環境ごとの違い
test('開発用は、スタックと一緒にデータも消える', () => {
  dev.data.hasResource('AWS::DynamoDB::GlobalTable', { DeletionPolicy: 'Delete' });
  dev.data.hasResource('AWS::S3::Bucket', { DeletionPolicy: 'Delete' });
  expect(dev.dataStack.terminationProtection).toBeFalsy();
});

test('本番用は、データを残し、削除も止める', () => {
  prod.data.hasResource('AWS::DynamoDB::GlobalTable', {
    DeletionPolicy: 'Retain',
    UpdateReplacePolicy: 'Retain',
    Properties: {
      Replicas: [
        Match.objectLike({
          DeletionProtectionEnabled: true,
          PointInTimeRecoverySpecification: { PointInTimeRecoveryEnabled: true },
        }),
      ],
    },
  });
  prod.data.hasResource('AWS::S3::Bucket', { DeletionPolicy: 'Retain', UpdateReplacePolicy: 'Retain' });
  expect(prod.dataStack.terminationProtection).toBe(true);
});

test('設定した値が、Lambda と API に届いている', () => {
  prod.api.hasResourceProperties('AWS::Lambda::Function', {
    MemorySize: 512,
    Environment: { Variables: Match.objectLike({ STAGE_LABEL: 'prod' }) },
  });
  prod.api.hasResourceProperties('AWS::ApiGatewayV2::Stage', {
    DefaultRouteSettings: { ThrottlingRateLimit: 50, ThrottlingBurstLimit: 100 },
  });
});
