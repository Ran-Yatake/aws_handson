import { Aws, CfnOutput, Duration, RemovalPolicy, Stack, StackProps, Tags, TimeZone } from 'aws-cdk-lib';
import * as backup from 'aws-cdk-lib/aws-backup';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
import * as events from 'aws-cdk-lib/aws-events';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as s3 from 'aws-cdk-lib/aws-s3';
import * as ssm from 'aws-cdk-lib/aws-ssm';
import { Construct } from 'constructs';
import { ReservationApi } from './reservation-api';

export interface PrimaryStackProps extends StackProps {
  readonly project: string;
  /** 大阪（DR）のリージョン。コピー先のボールト・レプリカのバケットの名前を組み立てるのに使う */
  readonly drRegion: string;
  /** 毎日のバックアップを残す日数 */
  readonly backupRetentionDays: number;
  /** 大阪へコピーしたバックアップを残す日数 */
  readonly copyRetentionDays: number;
  /** DynamoDB の PITR で戻れる日数（1〜35） */
  readonly pitrRecoveryDays: number;
}

/**
 * 東京（プライマリ）：ふだんお客さんが使う側。
 * 予約 API・予約のテーブル・サイトのバケット・AWS Backup（プラン・ボールト・大阪へのコピー）。
 */
export class PrimaryStack extends Stack {
  constructor(scope: Construct, id: string, props: PrimaryStackProps) {
    super(scope, id, props);
    const project = props.project;

    // ① 共通：教材のリソースの目印（tools/ の安全装置がこのタグを確かめる）
    Tags.of(this).add('Project', project);
    Tags.of(this).add('DrRole', 'primary');

    // 大阪側の名前は「決まった名前」で組み立てる（クロスリージョン参照・fromLookup を使わない）
    const drVaultName = `${project}-osaka-vault`;
    const drVaultArn = `arn:${Aws.PARTITION}:backup:${props.drRegion}:${Aws.ACCOUNT_ID}:backup-vault:${drVaultName}`;
    const replicaBucketName = `${project}-site-${Aws.ACCOUNT_ID}-${props.drRegion}`;

    // ② 予約のテーブル（DynamoDB・オンデマンド・PITR あり）
    const table = new dynamodb.Table(this, 'Reservations', {
      tableName: `${project}-reservations`,
      partitionKey: { name: 'id', type: dynamodb.AttributeType.STRING },
      billingMode: dynamodb.BillingMode.PAY_PER_REQUEST,
      pointInTimeRecoverySpecification: {
        pointInTimeRecoveryEnabled: true,
        recoveryPeriodInDays: props.pitrRecoveryDays,
      },
      deletionProtection: false, // 学習用：cdk destroy で消せるように（本番は true）
      removalPolicy: RemovalPolicy.DESTROY,
    });

    // ③ サイトのバケット（バージョニング + 大阪へのクロスリージョンレプリケーション）
    const replicaBucket = s3.Bucket.fromBucketAttributes(this, 'ReplicaBucket', {
      bucketName: replicaBucketName,
      region: props.drRegion,
    });
    const siteBucket = new s3.Bucket(this, 'SiteBucket', {
      bucketName: `${project}-site-${Aws.ACCOUNT_ID}-${Aws.REGION}`,
      versioned: true, // レプリケーションにも「上書き・削除から戻す」にも必要
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      encryption: s3.BucketEncryption.S3_MANAGED,
      enforceSSL: true,
      lifecycleRules: [
        // 古いバージョンは 7 日で消す（費用を抑える。本番は保存期間のルールに合わせる）
        { id: 'expire-old-versions', noncurrentVersionExpiration: Duration.days(7) },
      ],
      replicationRules: [
        {
          id: 'to-osaka',
          destination: replicaBucket,
          priority: 1,
          // 削除マーカーは大阪へ送らない（東京で誤って消しても、大阪には残る）
          deleteMarkerReplication: false,
        },
      ],
      autoDeleteObjects: true, // 学習用：cdk destroy で中身（古いバージョンも）ごと消す
      removalPolicy: RemovalPolicy.DESTROY,
    });

    // ④ 擬似障害のスイッチ（failover.py が on / off を切り替える）
    const maintenanceParam = new ssm.StringParameter(this, 'MaintenanceMode', {
      parameterName: `/${project}/maintenance-mode`,
      stringValue: 'off',
      description: 'on にすると東京の予約 API が 503 を返す（DR 訓練用の擬似障害）',
    });

    // ⑤ 予約 API（API Gateway + Lambda）
    const api = new ReservationApi(this, 'Api', {
      project,
      siteRole: 'primary',
      tableName: table.tableName,
      maintenanceParam: maintenanceParam.parameterName,
    });
    table.grantReadWriteData(api.fn);
    api.fn.addToRolePolicy(new iam.PolicyStatement({
      actions: ['dynamodb:DescribeTable'],
      resources: [table.tableArn],
    }));
    maintenanceParam.grantRead(api.fn);

    // ⑥ バックアップの保管庫（ボールト）。中にリカバリーポイントが残っていると削除に失敗する（08 章）
    const vault = new backup.BackupVault(this, 'Vault', {
      backupVaultName: `${project}-tokyo-vault`,
      removalPolicy: RemovalPolicy.DESTROY,
      // Vault Lock（lockConfiguration）は使わない。コンプライアンスモードにすると期間が過ぎるまで誰も消せなくなる
    });

    // ⑦ AWS Backup が使う IAM ロール（tools/ のオンデマンドのバックアップ・リストアでも使う）
    const backupRole = new iam.Role(this, 'BackupRole', {
      roleName: `${project}-backup-role-${Aws.REGION}`,
      assumedBy: new iam.ServicePrincipal('backup.amazonaws.com'),
      managedPolicies: [
        iam.ManagedPolicy.fromAwsManagedPolicyName('service-role/AWSBackupServiceRolePolicyForBackup'),
        iam.ManagedPolicy.fromAwsManagedPolicyName('service-role/AWSBackupServiceRolePolicyForRestores'),
      ],
    });

    // ⑧ バックアッププラン：毎日 3:00（日本時間）にバックアップ → 大阪のボールトへコピー
    const plan = new backup.BackupPlan(this, 'Plan', {
      backupPlanName: `${project}-daily`,
      backupVault: vault,
    });
    plan.addRule(new backup.BackupPlanRule({
      ruleName: 'daily-with-osaka-copy',
      scheduleExpression: events.Schedule.cron({ minute: '0', hour: '3' }),
      scheduleExpressionTimezone: TimeZone.ASIA_TOKYO,
      startWindow: Duration.hours(1),
      completionWindow: Duration.hours(3),
      deleteAfter: Duration.days(props.backupRetentionDays),
      copyActions: [{
        destinationBackupVault: backup.BackupVault.fromBackupVaultArn(this, 'OsakaVault', drVaultArn),
        deleteAfter: Duration.days(props.copyRetentionDays),
      }],
      recoveryPointTags: { Project: project },
    }));

    // ⑨ バックアップの対象：予約のテーブル（S3 はバージョニング + レプリケーションで守る）
    plan.addSelection('Selection', {
      backupSelectionName: `${project}-reservations`,
      resources: [backup.BackupResource.fromDynamoDbTable(table)],
      role: backupRole,
    });

    // ⑩ 出力（tools/ のスクリプトが読む）
    const out = (key: string, value: string, description: string) =>
      new CfnOutput(this, key, { value, description });
    out('ApiUrl', api.api.url, '東京の予約 API の URL');
    out('ApiHost', `${api.api.restApiId}.execute-api.${Aws.REGION}.amazonaws.com`, '東京の API のホスト名（07 章の primaryApiHost）');
    out('TableName', table.tableName, '予約のテーブル');
    out('TableArn', table.tableArn, '予約のテーブルの ARN');
    out('SiteBucketName', siteBucket.bucketName, 'サイトのバケット（東京）');
    out('ReplicaBucketName', replicaBucketName, 'レプリカのバケット（大阪）');
    out('VaultName', vault.backupVaultName, '東京のバックアップボールト');
    out('DrVaultArn', drVaultArn, '大阪のバックアップボールトの ARN（コピー先）');
    out('BackupRoleArn', backupRole.roleArn, 'AWS Backup が使うロール');
    out('BackupPlanId', plan.backupPlanId, 'バックアッププランの ID');
    out('MaintenanceParam', maintenanceParam.parameterName, '擬似障害のスイッチ');
    out('ApiFunctionName', api.fn.functionName, '東京の API の Lambda');
  }
}
