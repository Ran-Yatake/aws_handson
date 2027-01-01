import { CfnOutput, Duration, RemovalPolicy, Stack, StackProps } from 'aws-cdk-lib';
import { CfnTrail } from 'aws-cdk-lib/aws-cloudtrail';
import { Effect, PolicyStatement, ServicePrincipal } from 'aws-cdk-lib/aws-iam';
import { BlockPublicAccess, Bucket, BucketEncryption, ObjectOwnership } from 'aws-cdk-lib/aws-s3';
import { Construct } from 'constructs';

export interface LogStackProps extends StackProps {
  readonly orgId: string;
  readonly logRetentionDays: number;
}

export class LogStack extends Stack {
  constructor(scope: Construct, id: string, props: LogStackProps) {
    super(scope, id, props);

    const trailName = 'suzukake-org-trail';
    const trailArn = `arn:aws:cloudtrail:${this.region}:${this.account}:trail/${trailName}`;

    // ⑨ ログを集めるバケット
    const bucket = new Bucket(this, 'TrailBucket', {
      bucketName: `${trailName}-${this.account}`,
      encryption: BucketEncryption.S3_MANAGED,
      blockPublicAccess: BlockPublicAccess.BLOCK_ALL,
      objectOwnership: ObjectOwnership.BUCKET_OWNER_ENFORCED,
      enforceSSL: true,
      lifecycleRules: [{ expiration: Duration.days(props.logRetentionDays) }],
      // 学習用なので、スタックといっしょに消せるようにする。
      // ただし、中身を自動で消す設定（autoDeleteObjects）は付けない。ログは、うっかり消えてはいけないため
      removalPolicy: RemovalPolicy.DESTROY,
    });

    // ⑩ この証跡（trailArn）からの書き込みだけを許可する
    const cloudtrail = new ServicePrincipal('cloudtrail.amazonaws.com');
    bucket.addToResourcePolicy(
      new PolicyStatement({
        sid: 'AWSCloudTrailAclCheck',
        effect: Effect.ALLOW,
        principals: [cloudtrail],
        actions: ['s3:GetBucketAcl'],
        resources: [bucket.bucketArn],
        conditions: { StringEquals: { 'aws:SourceArn': trailArn } },
      }),
    );
    bucket.addToResourcePolicy(
      new PolicyStatement({
        sid: 'AWSCloudTrailWrite',
        effect: Effect.ALLOW,
        principals: [cloudtrail],
        actions: ['s3:PutObject'],
        resources: [
          bucket.arnForObjects(`AWSLogs/${this.account}/*`), // 管理アカウントの分
          bucket.arnForObjects(`AWSLogs/${props.orgId}/*`), // 組織の全アカウントの分
        ],
        conditions: {
          StringEquals: { 'aws:SourceArn': trailArn, 's3:x-amz-acl': 'bucket-owner-full-control' },
        },
      }),
    );

    // ⑪ 組織の証跡。管理イベント（設定の変更など）だけを記録する
    const trail = new CfnTrail(this, 'OrgTrail', {
      trailName,
      s3BucketName: bucket.bucketName,
      isLogging: true,
      isOrganizationTrail: true,
      isMultiRegionTrail: true,
      includeGlobalServiceEvents: true,
      enableLogFileValidation: true,
    });
    // バケットポリシーができる前に証跡を作ると失敗するので、順番を決める
    trail.node.addDependency(bucket.policy!);

    new CfnOutput(this, 'TrailBucketName', { value: bucket.bucketName });
    new CfnOutput(this, 'TrailName', { value: trailName });
  }
}
