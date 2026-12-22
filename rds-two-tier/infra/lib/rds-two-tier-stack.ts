import * as fs from 'fs';
import * as path from 'path';
import { CfnOutput, Duration, RemovalPolicy, Stack, StackProps, Tags } from 'aws-cdk-lib';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as rds from 'aws-cdk-lib/aws-rds';
import { Construct } from 'constructs';

export interface RdsTwoTierStackProps extends StackProps {
  /** 使う AZ（2 つ）。DB サブネットグループには 2 つ以上の AZ が必要 */
  readonly availabilityZones: string[];
  /** Web サイト（80 番）を開く相手。自分の IP/32 にするのがおすすめ */
  readonly allowedCidr: string;
  /** true なら、スタックの削除時に RDS の最終スナップショットを残す */
  readonly snapshotOnDelete: boolean;
}

/**
 * ほしぞら珈琲の予約アプリ：Web 層（EC2・パブリック）＋ DB 層（RDS for MySQL・プライベート）
 * コンソールで作ったもの（03〜05 章）と同じ構成を、コードで作る（07 章）
 */
export class RdsTwoTierStack extends Stack {
  constructor(scope: Construct, id: string, props: RdsTwoTierStackProps) {
    super(scope, id, props);
    const prefix = 'rds-two-tier';
    Tags.of(this).add('Project', prefix);

    // ① VPC：パブリックサブネット ×2（Web 層）とプライベートサブネット ×2（DB 層）。NAT ゲートウェイは作らない
    const vpc = new ec2.Vpc(this, 'Vpc', {
      vpcName: `${prefix}-vpc`,
      ipAddresses: ec2.IpAddresses.cidr('10.1.0.0/16'),
      availabilityZones: props.availabilityZones,
      natGateways: 0,
      subnetConfiguration: [
        { name: 'public', subnetType: ec2.SubnetType.PUBLIC, cidrMask: 24 },
        { name: 'db', subnetType: ec2.SubnetType.PRIVATE_ISOLATED, cidrMask: 24 },
      ],
      // コンソールの VPC ウィザードに合わせて、デフォルト SG の変更（補助の Lambda が作られる）はしない
      restrictDefaultSecurityGroup: false,
      // ② S3 ゲートウェイエンドポイント：プライベートサブネットからも S3（と S3 上の Amazon Linux のリポジトリ）に届く
      gatewayEndpoints: {
        S3: { service: ec2.GatewayVpcEndpointAwsService.S3, subnets: [{ subnetType: ec2.SubnetType.PRIVATE_ISOLATED }] },
      },
    });

    // ③ Web 層の SG：HTTP(80) だけを許可。SSH(22) は開けない（Session Manager を使う）
    const webSg = new ec2.SecurityGroup(this, 'WebSg', {
      vpc,
      securityGroupName: `${prefix}-web-sg`,
      description: 'Web tier: HTTP from allowed CIDR only (no SSH)',
      allowAllOutbound: true,
    });
    webSg.addIngressRule(ec2.Peer.ipv4(props.allowedCidr), ec2.Port.tcp(80), 'HTTP from allowed CIDR');

    // ④ DB 層の SG：MySQL(3306) を「Web 層の SG が付いたもの」からだけ許可（IP ではなく SG を参照する）
    const dbSg = new ec2.SecurityGroup(this, 'DbSg', {
      vpc,
      securityGroupName: `${prefix}-db-sg`,
      description: 'DB tier: MySQL from web tier SG only',
      allowAllOutbound: false,
    });
    dbSg.addIngressRule(webSg, ec2.Port.tcp(3306), 'MySQL from web tier');

    // ⑤ DB サブネットグループ：RDS を置いてよいサブネット（2 つの AZ のプライベートサブネット）
    const subnetGroup = new rds.SubnetGroup(this, 'DbSubnetGroup', {
      subnetGroupName: `${prefix}-db-subnets`,
      description: 'Private subnets for RDS (2 AZs)',
      vpc,
      vpcSubnets: { subnetType: ec2.SubnetType.PRIVATE_ISOLATED },
      removalPolicy: RemovalPolicy.DESTROY,
    });

    // ⑥ パラメータグループ：MySQL の設定。日本時間にして、暗号化（TLS）された接続だけを受け付ける
    const engine = rds.DatabaseInstanceEngine.mysql({
      version: rds.MysqlEngineVersion.of('8.4', '8.4'), // 8.4 の最新のマイナーバージョン（作成時に RDS が決める）
    });
    const parameterGroup = new rds.ParameterGroup(this, 'DbParams', {
      engine,
      name: `${prefix}-mysql84`,
      description: 'Hoshizora Coffee: JST and TLS only',
      parameters: {
        time_zone: 'Asia/Tokyo',
        require_secure_transport: '1',
      },
      removalPolicy: RemovalPolicy.DESTROY,
    });

    // ⑦ RDS for MySQL：db.t4g.micro・シングル AZ・20 GB（gp3）・暗号化・自動バックアップ 1 日
    //    パスワードは RDS が作って Secrets Manager で管理する（コードにもテンプレートにも出てこない）
    const db = new rds.DatabaseInstance(this, 'Db', {
      instanceIdentifier: `${prefix}-db`,
      engine,
      instanceType: ec2.InstanceType.of(ec2.InstanceClass.T4G, ec2.InstanceSize.MICRO),
      vpc,
      subnetGroup,
      securityGroups: [dbSg],
      publiclyAccessible: false,
      multiAz: false,
      credentials: rds.Credentials.fromUsername('admin'),
      manageMasterUserPassword: true,
      databaseName: 'hoshizora',
      parameterGroup,
      allocatedStorage: 20,
      storageType: rds.StorageType.GP3,
      storageEncrypted: true, // 暗号化は作成時にしか選べない
      backupRetention: Duration.days(1),
      preferredBackupWindow: '18:00-18:30', // UTC。日本時間の 3:00〜3:30
      deleteAutomatedBackups: true,
      autoMinorVersionUpgrade: true,
      enablePerformanceInsights: true,
      databaseInsightsMode: rds.DatabaseInsightsMode.STANDARD, // 無料の範囲（7 日間）
      deletionProtection: false, // 学習用。本番では true
      removalPolicy: props.snapshotOnDelete ? RemovalPolicy.SNAPSHOT : RemovalPolicy.DESTROY,
    });
    const dbSecret = db.secret!; // RDS が管理するシークレット（rds!db-...）

    // ⑧ EC2 の IAM ロール：Session Manager で入るための権限 ＋ このシークレットだけを読む権限
    const role = new iam.Role(this, 'WebRole', {
      roleName: `${prefix}-web-role`,
      assumedBy: new iam.ServicePrincipal('ec2.amazonaws.com'),
      managedPolicies: [iam.ManagedPolicy.fromAwsManagedPolicyName('AmazonSSMManagedInstanceCore')],
    });
    dbSecret.grantRead(role);

    // ⑨ user data：コンソール版と同じ app/user-data.sh の 2 行（接続先とシークレット）を、作った RDS の値に置き換える
    const script = fs
      .readFileSync(path.join(__dirname, '..', '..', 'app', 'user-data.sh'), 'utf-8')
      .replace('DB_HOST="__DB_HOST__"', `DB_HOST="${db.dbInstanceEndpointAddress}"`)
      .replace('DB_SECRET_ARN="__DB_SECRET_ARN__"', `DB_SECRET_ARN="${dbSecret.secretArn}"`)
      .replace('APP_REGION="ap-northeast-1"', `APP_REGION="${this.region}"`);

    // ⑩ Web サーバー（EC2）：t4g.micro・Amazon Linux 2023・パブリックサブネット・IMDSv2 必須・キーペアなし
    const web = new ec2.Instance(this, 'HoshizoraWeb', {
      instanceName: `${prefix}-web`,
      vpc,
      vpcSubnets: { subnetType: ec2.SubnetType.PUBLIC },
      associatePublicIpAddress: true,
      securityGroup: webSg,
      role,
      instanceType: ec2.InstanceType.of(ec2.InstanceClass.T4G, ec2.InstanceSize.MICRO),
      // AMI は SSM パラメータ（Amazon Linux 2023 の最新・Arm 版）から、デプロイ時に決まる
      machineImage: ec2.MachineImage.latestAmazonLinux2023({ cpuType: ec2.AmazonLinuxCpuType.ARM_64 }),
      requireImdsv2: true,
      userData: ec2.UserData.custom(script),
      blockDevices: [
        { deviceName: '/dev/xvda', volume: ec2.BlockDeviceVolume.ebs(8, { volumeType: ec2.EbsDeviceVolumeType.GP3, encrypted: true }) },
      ],
    });
    // user data が RDS の値を使うので、RDS ができてから EC2 を作る（値の参照で自動的にそうなる）

    // ⑪ 出力：Web サイトの URL、Session Manager で入るコマンド、DB の情報
    new CfnOutput(this, 'SiteUrl', { value: `http://${web.instancePublicIp}/` });
    new CfnOutput(this, 'InstanceId', { value: web.instanceId });
    new CfnOutput(this, 'SessionCommand', { value: `aws ssm start-session --target ${web.instanceId} --region ${this.region}` });
    new CfnOutput(this, 'DbEndpoint', { value: db.dbInstanceEndpointAddress });
    new CfnOutput(this, 'DbSecretArn', { value: dbSecret.secretArn });
  }
}
