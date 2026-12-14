import { Aws, CfnOutput, Duration, RemovalPolicy, Stack, StackProps, Tags } from 'aws-cdk-lib';
import * as backup from 'aws-cdk-lib/aws-backup';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as s3 from 'aws-cdk-lib/aws-s3';
import { Construct } from 'constructs';
import { ReservationApi } from './reservation-api';

export interface DrStackProps extends StackProps {
  readonly project: string;
}

/**
 * 大阪（DR）：ふだんは「待機」しているだけの側（パイロットライト）。
 * バックアップのコピーを受け取るボールト・サイトのレプリカ・予約 API（データはリストアするまで空）。
 */
export class DrStack extends Stack {
  constructor(scope: Construct, id: string, props: DrStackProps) {
    super(scope, id, props);
    const project = props.project;

    // ⑪ 共通：教材のリソースの目印
    Tags.of(this).add('Project', project);
    Tags.of(this).add('DrRole', 'dr');

    // ⑫ コピーを受け取るボールト（名前は東京のスタックと約束した決まった名前）
    const vault = new backup.BackupVault(this, 'Vault', {
      backupVaultName: `${project}-osaka-vault`,
      removalPolicy: RemovalPolicy.DESTROY,
    });

    // ⑬ サイトのレプリカのバケット（東京からのレプリケーションの受け取り先。バージョニング必須）
    const replicaBucket = new s3.Bucket(this, 'ReplicaBucket', {
      bucketName: `${project}-site-${Aws.ACCOUNT_ID}-${Aws.REGION}`,
      versioned: true,
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      encryption: s3.BucketEncryption.S3_MANAGED,
      enforceSSL: true,
      lifecycleRules: [{ id: 'expire-old-versions', noncurrentVersionExpiration: Duration.days(7) }],
      autoDeleteObjects: true,
      removalPolicy: RemovalPolicy.DESTROY,
    });

    // ⑭ 大阪でリストアするときに AWS Backup が使うロール
    const backupRole = new iam.Role(this, 'BackupRole', {
      roleName: `${project}-backup-role-${Aws.REGION}`,
      assumedBy: new iam.ServicePrincipal('backup.amazonaws.com'),
      managedPolicies: [
        iam.ManagedPolicy.fromAwsManagedPolicyName('service-role/AWSBackupServiceRolePolicyForBackup'),
        iam.ManagedPolicy.fromAwsManagedPolicyName('service-role/AWSBackupServiceRolePolicyForRestores'),
      ],
    });

    // ⑮ 待機している予約 API。テーブルはまだない（06・07 章でバックアップからリストアして作る）
    const drTableName = `${project}-reservations-dr`;
    const drTableArn = `arn:${Aws.PARTITION}:dynamodb:${Aws.REGION}:${Aws.ACCOUNT_ID}:table/${drTableName}`;
    const api = new ReservationApi(this, 'Api', {
      project,
      siteRole: 'dr',
      tableName: drTableName,
    });
    api.fn.addToRolePolicy(new iam.PolicyStatement({
      actions: ['dynamodb:DescribeTable', 'dynamodb:GetItem', 'dynamodb:PutItem', 'dynamodb:Scan', 'dynamodb:Query', 'dynamodb:UpdateItem'],
      resources: [drTableArn],
    }));

    // 出力（tools/ のスクリプトが読む）
    const out = (key: string, value: string, description: string) =>
      new CfnOutput(this, key, { value, description });
    out('ApiUrl', api.api.url, '大阪の予約 API の URL');
    out('ApiHost', `${api.api.restApiId}.execute-api.${Aws.REGION}.amazonaws.com`, '大阪の API のホスト名（07 章の drApiHost）');
    out('DrTableName', drTableName, '大阪でリストアするテーブルの名前');
    out('VaultName', vault.backupVaultName, '大阪のバックアップボールト');
    out('ReplicaBucketName', replicaBucket.bucketName, 'レプリカのバケット（大阪）');
    out('BackupRoleArn', backupRole.roleArn, '大阪で AWS Backup が使うロール');
    out('ApiFunctionName', api.fn.functionName, '大阪の API の Lambda');
  }
}
