import * as path from 'path';
import { ArnFormat, CfnOutput, Duration, RemovalPolicy, Stack, StackProps, Tags } from 'aws-cdk-lib';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as rds from 'aws-cdk-lib/aws-rds';
import * as route53 from 'aws-cdk-lib/aws-route53';
import * as s3 from 'aws-cdk-lib/aws-s3';
import * as s3assets from 'aws-cdk-lib/aws-s3-assets';
import * as secretsmanager from 'aws-cdk-lib/aws-secretsmanager';
import * as ssm from 'aws-cdk-lib/aws-ssm';
import { Construct } from 'constructs';
import { linuxServer } from './linux-server';
import { filesBucketName } from './names';
import { AWS_CIDR, NetworkStack, OFFICE_CIDR } from './network-stack';

export interface AwsStackProps extends StackProps {
  readonly network: NetworkStack;
  /** アカウントに dms-vpc-role などがすでにあるときは false（05 章） */
  readonly createDmsRoles: boolean;
}

/** 引っ越し先：RDS for MariaDB・S3・新しいアプリのサーバー */
export class AwsStack extends Stack {
  readonly database: rds.DatabaseInstance;
  readonly targetDmsSecret: secretsmanager.Secret;

  constructor(scope: Construct, id: string, props: AwsStackProps) {
    super(scope, id, props);
    Tags.of(this).add('Project', 'onprem-migration');
    const { awsVpc, zone } = props.network;

    // ① 添付ファイルの置き場所。古い版を残すので、上書きや削除のまちがいから戻せる
    const bucket = new s3.Bucket(this, 'Files', {
      bucketName: filesBucketName(this),
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      encryption: s3.BucketEncryption.S3_MANAGED,
      enforceSSL: true,
      versioned: true,
      lifecycleRules: [{ noncurrentVersionExpiration: Duration.days(30), abortIncompleteMultipartUploadAfter: Duration.days(7) }],
      removalPolicy: RemovalPolicy.DESTROY, // 学習用。本番では RETAIN
      autoDeleteObjects: true,
    });

    // ② データベース。同じ MariaDB のまま、サポート中の版に上げる（Replatform）
    const engine = rds.DatabaseInstanceEngine.mariaDb({
      version: rds.MariaDbEngineVersion.of('11.4', '11.4'), // 細かい版は、作るときに RDS が決める
    });
    this.database = new rds.DatabaseInstance(this, 'Db', {
      instanceIdentifier: 'onprem-migration-db',
      engine,
      instanceType: ec2.InstanceType.of(ec2.InstanceClass.T4G, ec2.InstanceSize.MICRO),
      vpc: awsVpc,
      vpcSubnets: { subnetType: ec2.SubnetType.PRIVATE_ISOLATED },
      publiclyAccessible: false,
      multiAz: false, // 学習用。本番では true
      credentials: rds.Credentials.fromUsername('admin'),
      manageMasterUserPassword: true,
      parameterGroup: new rds.ParameterGroup(this, 'DbParams', {
        engine,
        name: 'onprem-migration-mariadb114',
        description: 'TLS only, JST, allow DMS full load',
        parameters: {
          require_secure_transport: '1', // 暗号化していない接続を断る
          local_infile: '1', // DMS のフルロードが使う
          time_zone: 'Asia/Tokyo',
        },
        removalPolicy: RemovalPolicy.DESTROY,
      }),
      caCertificate: rds.CaCertificate.RDS_CA_RSA2048_G1,
      allocatedStorage: 20,
      storageType: rds.StorageType.GP3,
      storageEncrypted: true,
      backupRetention: Duration.days(1),
      preferredBackupWindow: '18:00-18:30', // UTC。日本時間の 3:00〜3:30
      preferredMaintenanceWindow: 'sat:19:00-sat:19:30', // UTC。日本時間の日曜 4:00〜4:30。バックアップと重ねない
      deleteAutomatedBackups: true,
      deletionProtection: false, // 学習用。本番では true
      removalPolicy: RemovalPolicy.DESTROY,
    });

    // ③ アプリ用と、DMS 用のユーザー。パスワードは Secrets Manager が作る
    const userSecret = (name: string, username: string, description: string) =>
      new secretsmanager.Secret(this, name, {
        secretName: `onprem-migration/${username === 'dms_target' ? 'target-dms' : 'app-db'}`,
        description,
        generateSecretString: {
          secretStringTemplate: JSON.stringify({ username }),
          generateStringKey: 'password',
          excludePunctuation: true,
          passwordLength: 24,
        },
        removalPolicy: RemovalPolicy.DESTROY,
      });
    const appSecret = userSecret('AppDb', 'asagiri_app', 'Application user on RDS');
    this.targetDmsSecret = userSecret('TargetDms', 'dms_target', 'DMS user on RDS');

    // ④ 新しいアプリのサーバー。アプリのコードは、古いサーバーと同じもの
    const code = new s3assets.Asset(this, 'App', {
      path: path.join(__dirname, '..', '..', 'app'),
      exclude: ['tests', 'office', '**/__pycache__'],
    });
    const server = linuxServer(this, 'NewServer', {
      name: 'onprem-migration-new-server',
      vpc: awsVpc,
      size: ec2.InstanceSize.MICRO,
      asset: code,
      folder: '/opt/asagiri',
      setup: `bash /opt/asagiri/setup/setup-new.sh ${bucket.bucketName}`,
    });
    for (const cidr of [OFFICE_CIDR, AWS_CIDR]) server.connections.allowFrom(ec2.Peer.ipv4(cidr), ec2.Port.tcp(80), `HTTP from ${cidr}`);
    this.database.connections.allowDefaultPortFrom(server, 'MariaDB from new server');

    // ⑤ 設定。アプリが「どこにつなぐか」は、コードではなく、ここで決まる
    const settings: Record<string, string> = {
      'app/server-label': '新しいサーバー（AWS）',
      'app/mode': 'readonly', // 切り替えの日まで、書き込ませない
      'app/files-dir': '/srv/asagiri/files',
      'app/export-dir': '/srv/asagiri/export',
      'app/db-host': this.database.dbInstanceEndpointAddress,
      'app/db-name': 'asagiri',
      'app/db-secret-id': appSecret.secretName,
      'target/master-secret-id': this.database.secret!.secretArn,
    };
    for (const [name, value] of Object.entries(settings)) {
      const parameter = new ssm.StringParameter(this, `Param-${name.replace('/', '-')}`, {
        parameterName: `/onprem-migration/${name}`,
        stringValue: value,
      });
      server.node.addDependency(parameter); // 起動してすぐに読むので、先に作っておく
    }

    // ⑥ サーバーの権限。必要な設定・シークレット・フォルダだけ
    bucket.grantRead(server, 'files/*');
    bucket.grantRead(server, 'export/*');
    server.addToRolePolicy(new iam.PolicyStatement({
      actions: ['s3:PutObject', 's3:AbortMultipartUpload'],
      resources: [bucket.arnForObjects('files/*'), bucket.arnForObjects('export/*')],
    }));
    server.addToRolePolicy(new iam.PolicyStatement({
      actions: ['ssm:GetParameter', 'ssm:GetParametersByPath'],
      resources: [this.formatArn({ service: 'ssm', resource: 'parameter', resourceName: 'onprem-migration/*' })],
    }));
    server.addToRolePolicy(new iam.PolicyStatement({
      actions: ['ssm:PutParameter'],
      resources: [this.formatArn({ service: 'ssm', resource: 'parameter', resourceName: 'onprem-migration/app/mode' })],
    }));
    appSecret.grantRead(server);
    // ★ 下の 3 つは、引っ越しの作業のためだけの権限。本番では、作業用の別のサーバーに持たせる
    this.targetDmsSecret.grantRead(server);
    this.database.secret!.grantRead(server);
    server.addToRolePolicy(new iam.PolicyStatement({
      actions: ['secretsmanager:GetSecretValue'],
      resources: [this.formatArn({
        service: 'secretsmanager', resource: 'secret', resourceName: 'onprem-migration/source-dms-*', arnFormat: ArnFormat.COLON_RESOURCE_NAME,
      })],
    }));

    new route53.ARecord(this, 'Name', {
      zone,
      recordName: 'new-server',
      target: route53.RecordTarget.fromIpAddresses(server.instancePrivateIp),
      ttl: Duration.seconds(60),
    });

    // ⑦ DMS が決まった名前で探す、2 つのロール。できてから使えるまで少しかかるので、DMS より先に作る
    if (props.createDmsRoles) {
      const dmsRole = (roleName: string, policy: string) => new iam.Role(this, roleName, {
        roleName,
        assumedBy: new iam.ServicePrincipal('dms.amazonaws.com'),
        managedPolicies: [iam.ManagedPolicy.fromAwsManagedPolicyName(`service-role/${policy}`)],
      });
      dmsRole('dms-vpc-role', 'AmazonDMSVPCManagementRole');
      dmsRole('dms-cloudwatch-logs-role', 'AmazonDMSCloudWatchLogsRole');
    }

    // ⑧ DMS のスタックが使う値を、先に公開しておく。DMS はあとから作るので、これがないと
    //    `cdk deploy -e OnpremMigrationDms` が「エクスポートが見つからない」で失敗する
    this.exportValue(this.database.connections.securityGroups[0].securityGroupId);
    this.exportValue(this.database.dbInstanceEndpointAddress);
    this.exportValue(this.targetDmsSecret.secretArn);

    new CfnOutput(this, 'NewServerId', { value: server.instanceId });
    new CfnOutput(this, 'FilesBucketName', { value: bucket.bucketName });
    new CfnOutput(this, 'DbEndpoint', { value: this.database.dbInstanceEndpointAddress });
  }
}
