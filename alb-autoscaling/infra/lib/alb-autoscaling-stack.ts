import * as fs from 'fs';
import * as path from 'path';
import { CfnOutput, Duration, RemovalPolicy, Stack, StackProps, Tags } from 'aws-cdk-lib';
import { Construct } from 'constructs';
import * as autoscaling from 'aws-cdk-lib/aws-autoscaling';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import * as elbv2 from 'aws-cdk-lib/aws-elasticloadbalancingv2';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as s3 from 'aws-cdk-lib/aws-s3';

export interface AlbAutoscalingStackProps extends StackProps {
  /** 使う AZ（2 つ）。例: ['ap-northeast-1a', 'ap-northeast-1c'] */
  readonly availabilityZones: string[];
  /** インスタンスタイプ（例: t3.micro） */
  readonly instanceType: string;
  /** Auto Scaling グループの最小・最大の台数 */
  readonly minCapacity: number;
  readonly maxCapacity: number;
  /** ターゲット追跡スケーリングの目標の CPU 使用率（%） */
  readonly cpuTargetPercent: number;
  /** /info/ を 8080 番の別ターゲットグループに送るルールを作るか（06 章・任意） */
  readonly enablePathRouting: boolean;
  /** ALB のアクセスログを S3 に保存するか（06 章・任意） */
  readonly enableAccessLogs: boolean;
}

const PROJECT = 'alb-autoscaling';

export class AlbAutoscalingStack extends Stack {
  constructor(scope: Construct, id: string, props: AlbAutoscalingStackProps) {
    super(scope, id, props);

    Tags.of(this).add('Project', PROJECT);

    // ① VPC：2 つの AZ に パブリックサブネット だけ（NAT ゲートウェイなし＝費用を抑える）
    //    本番では、インスタンスはプライベートサブネットに置く（09 章の発展課題）
    const vpc = new ec2.Vpc(this, 'Vpc', {
      vpcName: `${PROJECT}-vpc`,
      ipAddresses: ec2.IpAddresses.cidr('10.0.0.0/16'),
      availabilityZones: props.availabilityZones,
      natGateways: 0,
      subnetConfiguration: [
        // パブリックサブネットでは、起動したインスタンスにパブリック IPv4 が自動で付く
        { name: 'public', subnetType: ec2.SubnetType.PUBLIC, cidrMask: 24 },
      ],
    });

    // ② ALB 用のセキュリティグループ：インターネットから 80 番だけを受け付ける
    const albSg = new ec2.SecurityGroup(this, 'AlbSg', {
      vpc,
      securityGroupName: `${PROJECT}-alb-sg`,
      description: 'ALB: allow HTTP 80 from the internet',
      allowAllOutbound: true,
    });
    albSg.addIngressRule(ec2.Peer.anyIpv4(), ec2.Port.tcp(80), 'HTTP from anywhere');

    // ③ Web サーバー用のセキュリティグループ：ALB の SG からだけ 80 番（と 8080 番）を許可（SG 参照）
    //    22 番（SSH）は開けない。ログインは Session Manager で行う
    const webSg = new ec2.SecurityGroup(this, 'WebSg', {
      vpc,
      securityGroupName: `${PROJECT}-web-sg`,
      description: 'Web servers: allow HTTP only from the ALB security group',
      allowAllOutbound: true, // dnf でパッケージを入れる・SSM につなぐために外向きは許可
    });
    webSg.addIngressRule(albSg, ec2.Port.tcp(80), 'HTTP from ALB only');
    if (props.enablePathRouting) {
      webSg.addIngressRule(albSg, ec2.Port.tcp(8080), 'info site from ALB only');
    }

    // ④ EC2 用の IAM ロール：Session Manager で接続するための権限だけ
    const role = new iam.Role(this, 'WebRole', {
      roleName: `${PROJECT}-web-ec2-role`,
      assumedBy: new iam.ServicePrincipal('ec2.amazonaws.com'),
      managedPolicies: [iam.ManagedPolicy.fromAwsManagedPolicyName('AmazonSSMManagedInstanceCore')],
    });

    // ⑤ 起動テンプレート：AMI・タイプ・SG・ロール・IMDSv2・ユーザーデータを 1 つにまとめた「設計図」
    const userData = ec2.UserData.custom(
      fs.readFileSync(path.join(__dirname, '..', '..', 'userdata', 'web.sh'), 'utf8'),
    );
    const launchTemplate = new ec2.LaunchTemplate(this, 'WebLaunchTemplate', {
      launchTemplateName: `${PROJECT}-web-lt`,
      machineImage: ec2.MachineImage.latestAmazonLinux2023(), // 最新の AMI ID はデプロイ時に SSM パラメータから解決
      instanceType: new ec2.InstanceType(props.instanceType),
      securityGroup: webSg,
      role,
      userData,
      requireImdsv2: true,        // IMDSv2（トークン必須）
      detailedMonitoring: true,   // CloudWatch のメトリクスを 1 分間隔にする（スケーリングの反応を速く）
      blockDevices: [
        {
          deviceName: '/dev/xvda',
          volume: ec2.BlockDeviceVolume.ebs(8, { volumeType: ec2.EbsDeviceVolumeType.GP3, encrypted: true }),
        },
      ],
    });
    Tags.of(launchTemplate).add('Name', `${PROJECT}-web`); // 起動したインスタンスの名前

    // ⑥ Auto Scaling グループ：2 つの AZ に、最小 2 台・最大 4 台
    const asg = new autoscaling.AutoScalingGroup(this, 'WebAsg', {
      autoScalingGroupName: `${PROJECT}-asg`,
      vpc,
      vpcSubnets: { subnetType: ec2.SubnetType.PUBLIC },
      launchTemplate,
      minCapacity: props.minCapacity,
      maxCapacity: props.maxCapacity,
      // 希望する容量（desired）は指定しない＝最小と同じ 2 台から始まる
      // （指定すると、再デプロイのたびにスケーリング後の台数が戻されてしまう）
      healthChecks: autoscaling.HealthChecks.withAdditionalChecks({
        additionalTypes: [autoscaling.AdditionalHealthCheckType.ELB], // ALB のヘルスチェックの結果も使う
        gracePeriod: Duration.seconds(120), // 起動直後の 120 秒は、不合格でも入れ替えない（猶予期間）
      }),
      defaultInstanceWarmup: Duration.seconds(60),
      groupMetrics: [autoscaling.GroupMetrics.all()], // 台数などのメトリクスを CloudWatch に送る（無料）
    });
    Tags.of(asg).add('Name', `${PROJECT}-web`);

    // ⑦ ターゲットグループとヘルスチェック
    const webTg = new elbv2.ApplicationTargetGroup(this, 'WebTg', {
      targetGroupName: `${PROJECT}-web-tg`,
      vpc,
      port: 80,
      protocol: elbv2.ApplicationProtocol.HTTP,
      targetType: elbv2.TargetType.INSTANCE,
      targets: [asg], // ASG が起動・終了したインスタンスを、自動で登録・解除する
      healthCheck: {
        path: '/health.html',
        healthyHttpCodes: '200',
        interval: Duration.seconds(10),
        timeout: Duration.seconds(5),
        healthyThresholdCount: 2,
        unhealthyThresholdCount: 2,
      },
      deregistrationDelay: Duration.seconds(30), // 登録解除の遅延（Connection Draining）。既定は 300 秒
    });

    // ⑧ ALB（インターネット向け・2 つの AZ）とリスナー（HTTP:80）
    const alb = new elbv2.ApplicationLoadBalancer(this, 'Alb', {
      loadBalancerName: `${PROJECT}-alb`,
      vpc,
      internetFacing: true,
      securityGroup: albSg,
      vpcSubnets: { subnetType: ec2.SubnetType.PUBLIC },
    });
    const listener = alb.addListener('Http', {
      port: 80,
      protocol: elbv2.ApplicationProtocol.HTTP,
      open: false, // SG のルールは ② で自分で書いたので、CDK に追加させない
      defaultTargetGroups: [webTg],
    });

    // ⑨ ターゲット追跡スケーリング：平均 CPU 使用率を 50% に保つように台数を増減する
    asg.scaleOnCpuUtilization('CpuTarget', {
      targetUtilizationPercent: props.cpuTargetPercent,
    });

    // ⑩（任意）パスベースルーティング：/info/ だけを 8080 番の別ターゲットグループへ
    if (props.enablePathRouting) {
      const infoTg = new elbv2.ApplicationTargetGroup(this, 'InfoTg', {
        targetGroupName: `${PROJECT}-info-tg`,
        vpc,
        port: 8080,
        protocol: elbv2.ApplicationProtocol.HTTP,
        targetType: elbv2.TargetType.INSTANCE,
        targets: [asg], // 同じインスタンスの 8080 番を登録（1 つの ASG を 2 つのターゲットグループに）
        healthCheck: {
          path: '/info/health.html',
          interval: Duration.seconds(10),
          healthyThresholdCount: 2,
          unhealthyThresholdCount: 2,
        },
        deregistrationDelay: Duration.seconds(30),
      });
      new elbv2.ApplicationListenerRule(this, 'InfoRule', {
        listener,
        priority: 10,
        conditions: [elbv2.ListenerCondition.pathPatterns(['/info', '/info/*'])],
        action: elbv2.ListenerAction.forward([infoTg]),
      });
    }

    // ⑪（任意）ALB のアクセスログを S3 に保存する
    if (props.enableAccessLogs) {
      const logBucket = new s3.Bucket(this, 'AlbLogBucket', {
        encryption: s3.BucketEncryption.S3_MANAGED, // ALB のアクセスログは SSE-S3 のバケットに書ける
        blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
        enforceSSL: true,
        lifecycleRules: [{ expiration: Duration.days(7) }],
        removalPolicy: RemovalPolicy.DESTROY,
        autoDeleteObjects: true, // cdk destroy のときに中身ごと消す
      });
      alb.logAccessLogs(logBucket, 'alb'); // バケットポリシー（ELB からの書き込みの許可）も CDK が作る
      new CfnOutput(this, 'AccessLogBucket', { value: logBucket.bucketName });
    }

    // ⑫ 出力：ブラウザで開く URL と、CLI で使う名前
    new CfnOutput(this, 'SiteUrl', { value: `http://${alb.loadBalancerDnsName}/` });
    new CfnOutput(this, 'AutoScalingGroupName', { value: asg.autoScalingGroupName });
    new CfnOutput(this, 'TargetGroupArn', { value: webTg.targetGroupArn });
  }
}
