import { Aws, Stack, StackProps, Tags } from 'aws-cdk-lib';
import { Construct } from 'constructs';
import * as events from 'aws-cdk-lib/aws-events';
import * as targets from 'aws-cdk-lib/aws-events-targets';

export interface GlobalEventsStackProps extends StackProps {
  /** 転送先のリージョン（教材の本体がある東京） */
  readonly targetRegion: string;
}

/**
 * ⑯ グローバルなイベントの転送（us-east-1）
 *
 * IAM はリージョンのない「グローバルサービス」なので、CloudTrail が記録した IAM の操作（アクセスキーの作成など）と、
 * ルートユーザーのサインインのイベントは、us-east-1（バージニア北部）の EventBridge に届く。
 * そこで、us-east-1 に小さなルールを作り、東京の default イベントバスへ転送する。
 */
export class GlobalEventsStack extends Stack {
  constructor(scope: Construct, id: string, props: GlobalEventsStackProps) {
    super(scope, id, props);

    const project = 'security-auto-remediation';
    Tags.of(this).add('Project', project);

    // 転送先：東京の default イベントバス（ARN を組み立てる。fromLookup は使わない）
    const targetBus = events.EventBus.fromEventBusArn(
      this,
      'TargetBus',
      `arn:${Aws.PARTITION}:events:${props.targetRegion}:${Aws.ACCOUNT_ID}:event-bus/default`,
    );

    // IAM の危険な操作（アクセスキーの作成・ポリシーの直接付与など）
    new events.Rule(this, 'ForwardIamCalls', {
      ruleName: `${project}-forward-iam`,
      description: 'IAM の危険な操作を東京へ転送する',
      eventPattern: {
        source: ['aws.iam'],
        detailType: ['AWS API Call via CloudTrail'],
        detail: {
          eventName: ['CreateAccessKey', 'CreateLoginProfile', 'PutUserPolicy', 'AttachUserPolicy', 'CreateUser'],
        },
      },
      targets: [new targets.EventBus(targetBus)], // 転送用の IAM ロールは CDK が作る
    });

    // ルートユーザーのサインイン
    new events.Rule(this, 'ForwardRootSignIn', {
      ruleName: `${project}-forward-root-signin`,
      description: 'ルートユーザーのサインインを東京へ転送する',
      eventPattern: {
        source: ['aws.signin'],
        detailType: ['AWS Console Sign In via CloudTrail'],
        detail: { userIdentity: { type: ['Root'] } },
      },
      targets: [new targets.EventBus(targetBus)],
    });
  }
}
