import * as fs from 'fs';
import * as path from 'path';
import { CfnOutput, Duration, Stack, StackProps, Tags } from 'aws-cdk-lib';
import { Construct } from 'constructs';
import * as cloudwatch from 'aws-cdk-lib/aws-cloudwatch';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import * as iam from 'aws-cdk-lib/aws-iam';

export interface Ec2WebHostingStackProps extends StackProps {
  /** サブネットを置く AZ（例: ap-northeast-1a） */
  readonly availabilityZone: string;
  /** インスタンスタイプ（例: t3.micro） */
  readonly instanceType: string;
  /** true なら Elastic IP を作ってインスタンスに付ける（付けていない間も課金されるので注意） */
  readonly useElasticIp: boolean;
  /** true なら CPU 使用率のアラーム（通知先なし）を作る */
  readonly createCpuAlarm: boolean;
}

export class Ec2WebHostingStack extends Stack {
  constructor(scope: Construct, id: string, props: Ec2WebHostingStackProps) {
    super(scope, id, props);

    // ------------------------------------------------------------
    // ① 共通の設定：名前の先頭とタグ
    // ------------------------------------------------------------
    const project = 'ec2-web-hosting';
    // このスタックが作るものすべてに Project=ec2-web-hosting を付ける（後片付けの確認に使う）
    Tags.of(this).add('Project', project);

    // ------------------------------------------------------------
    // ② VPC：教材用の最小の VPC（パブリックサブネット 1 つ・NAT ゲートウェイなし）
    // ------------------------------------------------------------
    // コンソール編では「デフォルト VPC」を使った。CDK ではデフォルト VPC を探す（fromLookup）代わりに、
    // 同じ形（インターネットゲートウェイ + パブリックサブネット）の小さな VPC を自分で作る。
    const vpc = new ec2.Vpc(this, 'Vpc', {
      vpcName: `${project}-vpc`,
      ipAddresses: ec2.IpAddresses.cidr('10.0.0.0/16'),
      availabilityZones: [props.availabilityZone], // AZ は 1 つだけ（学習用。本番は 2 つ以上）
      natGateways: 0, // NAT ゲートウェイは時間課金なので作らない
      subnetConfiguration: [
        { name: 'public', subnetType: ec2.SubnetType.PUBLIC, cidrMask: 24 }, // 10.0.0.0/24
      ],
      restrictDefaultSecurityGroup: false, // 補助の Lambda を作らないため（このスタックでは既定の SG を使わない）
    });

    // ------------------------------------------------------------
    // ③ セキュリティグループ：HTTP（80 番）だけを公開する。SSH（22 番）は開けない
    // ------------------------------------------------------------
    const webSg = new ec2.SecurityGroup(this, 'WebSg', {
      vpc,
      securityGroupName: `${project}-web-sg`,
      description: 'Allow HTTP from anywhere (no SSH)',
      allowAllOutbound: true, // dnf でのパッケージ取得・Session Manager の通信に使う
    });
    webSg.addIngressRule(ec2.Peer.anyIpv4(), ec2.Port.tcp(80), 'HTTP from anywhere');
    // ★ 戻りの通信（レスポンス）のルールは不要。セキュリティグループは「ステートフル」だから

    // ------------------------------------------------------------
    // ④ IAM ロール：Session Manager で接続するための権限（アクセスキーは使わない）
    // ------------------------------------------------------------
    const role = new iam.Role(this, 'InstanceRole', {
      roleName: `${project}-ec2-ssm-role`,
      assumedBy: new iam.ServicePrincipal('ec2.amazonaws.com'),
      description: 'Allows the web server to be managed by Systems Manager (Session Manager)',
      managedPolicies: [iam.ManagedPolicy.fromAwsManagedPolicyName('AmazonSSMManagedInstanceCore')],
    });

    // ------------------------------------------------------------
    // ⑤ user data：初回の起動のときに 1 回だけ実行されるスクリプト（コンソール編と同じファイル）
    // ------------------------------------------------------------
    const script = fs.readFileSync(path.join(__dirname, '..', '..', 'web', 'user-data.sh'), 'utf8');
    const userData = ec2.UserData.custom(script);

    // ------------------------------------------------------------
    // ⑥ EC2 インスタンス：Amazon Linux 2023・t3.micro・gp3 8 GiB（暗号化）・IMDSv2 必須
    // ------------------------------------------------------------
    const instance = new ec2.Instance(this, 'WebServer', {
      instanceName: `${project}-cdk`,
      vpc,
      vpcSubnets: { subnetType: ec2.SubnetType.PUBLIC }, // パブリック IP が自動で付くサブネット
      instanceType: new ec2.InstanceType(props.instanceType),
      // 最新の AL2023 の AMI ID は、デプロイのときに SSM パラメータから読む（synth に認証情報は不要）
      machineImage: ec2.MachineImage.latestAmazonLinux2023(),
      securityGroup: webSg,
      role,
      userData,
      // user data を書き換えたら、インスタンスを作り直す（user data は初回の起動でしか動かないため）
      userDataCausesReplacement: true,
      requireImdsv2: true,
      blockDevices: [
        {
          deviceName: '/dev/xvda', // AL2023 のルートボリューム
          volume: ec2.BlockDeviceVolume.ebs(8, {
            volumeType: ec2.EbsDeviceVolumeType.GP3,
            encrypted: true,
            deleteOnTermination: true, // インスタンスを「終了」したら、この EBS も消える
          }),
        },
      ],
    });

    // ------------------------------------------------------------
    // ⑦ Elastic IP（任意）：止めて動かしても変わらない固定のパブリック IP
    // ------------------------------------------------------------
    let publicIp = instance.instancePublicIp;
    if (props.useElasticIp) {
      const eip = new ec2.CfnEIP(this, 'WebEip', {
        domain: 'vpc',
        instanceId: instance.instanceId,
        tags: [{ key: 'Name', value: `${project}-eip` }],
      });
      publicIp = eip.attrPublicIp;
    }

    // ------------------------------------------------------------
    // ⑧ CloudWatch アラーム（任意）：CPU 使用率が 5 分間 70% 以上なら「アラーム状態」にする
    // ------------------------------------------------------------
    if (props.createCpuAlarm) {
      const cpu = new cloudwatch.Metric({
        namespace: 'AWS/EC2',
        metricName: 'CPUUtilization',
        dimensionsMap: { InstanceId: instance.instanceId },
        statistic: 'Average',
        period: Duration.minutes(5), // 基本モニタリングは 5 分ごと
      });
      new cloudwatch.Alarm(this, 'CpuHighAlarm', {
        alarmName: `${project}-cpu-high`,
        alarmDescription: 'Komugido web server CPU >= 70% (no notification, for learning)',
        metric: cpu,
        threshold: 70,
        evaluationPeriods: 1,
        comparisonOperator: cloudwatch.ComparisonOperator.GREATER_THAN_OR_EQUAL_TO_THRESHOLD,
        treatMissingData: cloudwatch.TreatMissingData.NOT_BREACHING,
      });
    }

    // ------------------------------------------------------------
    // ⑨ 出力：ブラウザで開く URL と、Session Manager で接続するためのインスタンス ID
    // ------------------------------------------------------------
    new CfnOutput(this, 'InstanceId', { value: instance.instanceId });
    new CfnOutput(this, 'WebsiteUrl', { value: `http://${publicIp}/` });
    new CfnOutput(this, 'SessionManagerCommand', {
      value: `aws ssm start-session --target ${instance.instanceId}`,
    });
  }
}
