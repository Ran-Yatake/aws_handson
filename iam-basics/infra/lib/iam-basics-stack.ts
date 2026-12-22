import * as fs from 'fs';
import * as path from 'path';
import { CfnOutput, Duration, RemovalPolicy, Stack, StackProps, Tags } from 'aws-cdk-lib';
import { Construct } from 'constructs';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as s3 from 'aws-cdk-lib/aws-s3';
import * as s3deploy from 'aws-cdk-lib/aws-s3-deployment';

export interface IamBasicsStackProps extends StackProps {
  /** スイッチロールのときに MFA を必須にするか（cdk.json の requireMfaForSwitchRole） */
  readonly requireMfaForSwitchRole: boolean;
  /** 開発者のユーザーにパーミッションバウンダリを付けるか（cdk.json の attachBoundaryToDeveloper） */
  readonly attachBoundaryToDeveloper: boolean;
}

// policies/ のファイルがあるフォルダ（コンソール版で貼り付けたものと同じファイルを読む）
const policiesDir = path.join(__dirname, '..', '..', 'policies');
const sampleFilesDir = path.join(__dirname, '..', '..', 'sample-files');

export class IamBasicsStack extends Stack {
  constructor(scope: Construct, id: string, props: IamBasicsStackProps) {
    super(scope, id, props);

    // ① 共通の設定：名前の頭に付ける文字と、タグ
    const project = 'iam-basics';
    Tags.of(this).add('Project', project);

    const bucketName = `${project}-files-${this.account}`;
    const maintenanceRoleName = `${project}-s3-maintenance-role`;

    // policies/*.json を読み、コンソール版の名前を CDK 版の名前に置き換えて PolicyDocument にする
    //   tsubame-files-<ACCOUNT_ID>   → iam-basics-files-<アカウント ID>
    //   tsubame-s3-maintenance-role  → iam-basics-s3-maintenance-role
    //   <ACCOUNT_ID>                 → このスタックのアカウント ID
    const loadPolicy = (fileName: string): iam.PolicyDocument => {
      const text = fs
        .readFileSync(path.join(policiesDir, fileName), 'utf-8')
        .split('tsubame-files-<ACCOUNT_ID>').join(bucketName)
        .split('tsubame-s3-maintenance-role').join(maintenanceRoleName)
        .split('<ACCOUNT_ID>').join(this.account);
      return iam.PolicyDocument.fromJson(JSON.parse(text));
    };

    // ② ファイル置き場の S3 バケット（非公開・HTTPS 以外は拒否）
    const bucket = new s3.Bucket(this, 'FilesBucket', {
      bucketName,
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      objectOwnership: s3.ObjectOwnership.BUCKET_OWNER_ENFORCED,
      encryption: s3.BucketEncryption.S3_MANAGED,
      enforceSSL: true,
      removalPolicy: RemovalPolicy.DESTROY,
      autoDeleteObjects: true,
    });

    // ③ カスタマー管理ポリシー（policies/ の JSON をそのまま使う）
    const managed = (id: string, name: string, file: string, description: string) =>
      new iam.ManagedPolicy(this, id, {
        managedPolicyName: `${project}-${name}`,
        description,
        document: loadPolicy(file),
      });

    const designersS3 = managed('DesignersS3', 'designers-s3', 'tsubame-designers-s3.json', 'design/ read-write, shared/ read');
    const developersS3 = managed('DevelopersS3', 'developers-s3', 'tsubame-developers-s3.json', 'dev/ read-write, shared/ read');
    const accountingS3 = managed('AccountingS3', 'accounting-s3', 'tsubame-accounting-s3.json', 'accounting/ read-write, shared/ read');
    const denyAccounting = managed('DenyAccountingFolder', 'deny-accounting-folder', 'tsubame-deny-accounting-folder.json', 'Explicit deny for accounting/');
    const regionGuard = managed('RegionGuard', 'region-guard', 'tsubame-region-guard.json', 'Deny regions other than Tokyo (and us-east-1 for global services)');
    const assumeMaintenance = managed('AssumeMaintenance', 'developers-assume-maintenance', 'tsubame-developers-assume-maintenance.json', 'Allow switching to the S3 maintenance role');
    const boundary = managed('BoundaryS3Only', 'boundary-s3-only', 'tsubame-boundary-s3-only.json', 'Permissions boundary: S3 only');
    const maintenanceS3 = managed('MaintenanceS3', 'maintenance-s3', 'tsubame-maintenance-s3.json', 'Manage objects in the files bucket');
    const ec2SharedRead = managed('Ec2SharedRead', 'ec2-shared-read', 'tsubame-ec2-shared-read.json', 'Read shared/ only');

    // ④ グループ（AWS 管理ポリシー + カスタマー管理ポリシー）
    const designers = new iam.Group(this, 'Designers', {
      groupName: `${project}-designers`,
      managedPolicies: [designersS3],
    });
    const developers = new iam.Group(this, 'Developers', {
      groupName: `${project}-developers`,
      managedPolicies: [
        iam.ManagedPolicy.fromAwsManagedPolicyName('ReadOnlyAccess'),
        developersS3,
        denyAccounting,
        regionGuard,
        assumeMaintenance,
      ],
    });
    const accounting = new iam.Group(this, 'Accounting', {
      groupName: `${project}-accounting`,
      managedPolicies: [
        iam.ManagedPolicy.fromAwsManagedPolicyName('job-function/Billing'),
        accountingS3,
      ],
    });

    // ⑤ IAM ユーザー（パスワードは作らない。コンソールで「コンソールアクセスを有効化」して設定する）
    const users: Array<[string, string, iam.Group, string]> = [
      ['UserHana', 'hana', designers, 'design'],
      ['UserKen', 'ken', developers, 'dev'],
      ['UserMio', 'mio', accounting, 'accounting'],
    ];
    for (const [id, name, group, team] of users) {
      const user = new iam.User(this, id, {
        userName: `${project}-${name}`,
        groups: [group],
        // 開発者だけ、cdk.json の設定でバウンダリを付けられる（05 章の実験）
        permissionsBoundary: name === 'ken' && props.attachBoundaryToDeveloper ? boundary : undefined,
      });
      Tags.of(user).add('team', team); // ABAC（04 章の発展）で使うタグ
    }

    // ⑥ スイッチロール用のロール（信頼ポリシー：このアカウントのプリンシパル）
    const accountPrincipal = new iam.AccountRootPrincipal();
    const maintenanceRole = new iam.Role(this, 'MaintenanceRole', {
      roleName: maintenanceRoleName,
      description: 'Switch role for S3 maintenance (tsubame design)',
      assumedBy: props.requireMfaForSwitchRole
        ? accountPrincipal.withConditions({ Bool: { 'aws:MultiFactorAuthPresent': 'true' } })
        : accountPrincipal,
      maxSessionDuration: Duration.hours(1),
      managedPolicies: [maintenanceS3],
    });

    // ⑦ EC2 用のロールとインスタンスプロファイル（信頼ポリシー：ec2.amazonaws.com）
    const ec2Role = new iam.Role(this, 'Ec2AppRole', {
      roleName: `${project}-ec2-app-role`,
      description: 'EC2 role that can read shared/ only',
      assumedBy: new iam.ServicePrincipal('ec2.amazonaws.com'),
      managedPolicies: [
        iam.ManagedPolicy.fromAwsManagedPolicyName('AmazonSSMManagedInstanceCore'),
        ec2SharedRead,
      ],
    });
    const instanceProfile = new iam.InstanceProfile(this, 'Ec2AppInstanceProfile', {
      instanceProfileName: `${project}-ec2-app-role`,
      role: ec2Role,
    });

    // ⑧ ダミーのファイルをアップロード（sample-files/ → バケット）
    const deployLogGroup = new logs.LogGroup(this, 'DeployLogGroup', {
      logGroupName: `/aws/lambda/${project}-deploy`,
      retention: logs.RetentionDays.ONE_WEEK,
      removalPolicy: RemovalPolicy.DESTROY,
    });
    const deployment = new s3deploy.BucketDeployment(this, 'DeploySampleFiles', {
      sources: [s3deploy.Source.asset(sampleFilesDir)],
      destinationBucket: bucket,
      logGroup: deployLogGroup,
    });

    // ⑨ バケットポリシー（リソースベースのポリシー）：shared/ への書き込みはメンテナンス用ロールだけ
    //    コンソール版の bucket-policy-shared-write-guard.json と同じ考え方。
    //    CDK 版は、ファイルをアップロードする Lambda のロールも例外に加える。
    bucket.addToResourcePolicy(new iam.PolicyStatement({
      sid: 'DenySharedWriteExceptMaintenanceRole',
      effect: iam.Effect.DENY,
      principals: [new iam.AnyPrincipal()],
      actions: ['s3:PutObject'],
      resources: [bucket.arnForObjects('shared/*')],
      conditions: {
        ArnNotEquals: { 'aws:PrincipalArn': [maintenanceRole.roleArn, deployment.handlerRole.roleArn] },
      },
    }));

    // ⑩ 出力
    new CfnOutput(this, 'BucketName', { value: bucket.bucketName });
    new CfnOutput(this, 'SignInUrl', {
      value: `https://${this.account}.signin.aws.amazon.com/console`,
      description: 'IAM ユーザーのサインイン URL',
    });
    new CfnOutput(this, 'SwitchRoleUrl', {
      value: `https://signin.aws.amazon.com/switchrole?roleName=${maintenanceRoleName}&account=${this.account}`,
      description: 'スイッチロールの URL（開発者のユーザーで開く）',
    });
    new CfnOutput(this, 'Ec2InstanceProfileName', { value: instanceProfile.instanceProfileName });
  }
}
