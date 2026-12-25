import { CfnOutput, Duration, RemovalPolicy, Stack, StackProps, Tags } from 'aws-cdk-lib';
import { Construct } from 'constructs';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import * as ecr from 'aws-cdk-lib/aws-ecr';
import * as ecs from 'aws-cdk-lib/aws-ecs';
import * as elbv2 from 'aws-cdk-lib/aws-elasticloadbalancingv2';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as ssm from 'aws-cdk-lib/aws-ssm';
import { ImageBuild } from './image-build';

export interface EcsFargateBasicsStackProps extends StackProps {
  /** 使う 2 つの AZ（fromLookup を使わないように、名前で指定する） */
  readonly availabilityZones: string[];
  /** お品書きの季節（spring / summer） */
  readonly season: string;
  /** タスクの最小の数（ふだんの数） */
  readonly minTasks: number;
  /** タスクの最大の数 */
  readonly maxTasks: number;
  /** CPU 使用率の目標（ターゲット追跡） */
  readonly cpuTargetPercent: number;
}

export class EcsFargateBasicsStack extends Stack {
  constructor(scope: Construct, id: string, props: EcsFargateBasicsStackProps) {
    super(scope, id, props);

    // ① 共通の設定：名前の先頭とタグ
    const project = 'ecs-fargate-basics';
    const containerPort = 8000;
    Tags.of(this).add('Project', project);

    // ② ネットワーク：パブリックサブネットだけの VPC（★ NAT ゲートウェイは作らない）と、2 つの SG
    const vpc = new ec2.Vpc(this, 'Vpc', {
      vpcName: `${project}-vpc`,
      ipAddresses: ec2.IpAddresses.cidr('10.1.0.0/16'),
      availabilityZones: props.availabilityZones,
      natGateways: 0,
      subnetConfiguration: [{ name: 'public', subnetType: ec2.SubnetType.PUBLIC, cidrMask: 24 }],
    });
    const albSg = new ec2.SecurityGroup(this, 'AlbSg', {
      vpc,
      securityGroupName: `${project}-alb-sg`,
      description: 'ALB for Mamezo',
      allowAllOutbound: false, // 出ていく先はタスクだけ（下の addIngressRule に合わせて自分で書く）
    });
    const taskSg = new ec2.SecurityGroup(this, 'TaskSg', {
      vpc,
      securityGroupName: `${project}-task-sg`,
      description: 'Fargate tasks for Mamezo: only from the ALB',
    });
    albSg.addIngressRule(ec2.Peer.anyIpv4(), ec2.Port.tcp(80), 'HTTP from the internet');
    albSg.addEgressRule(taskSg, ec2.Port.tcp(containerPort), 'To the tasks');
    taskSg.addIngressRule(albSg, ec2.Port.tcp(containerPort), 'Only from the ALB');

    // ③ ECR のリポジトリ（イメージの置き場）
    const repository = new ecr.Repository(this, 'WebRepo', {
      repositoryName: `${project}-web`,
      imageTagMutability: ecr.TagMutability.IMMUTABLE, // 同じタグで上書きさせない
      lifecycleRules: [{ description: 'Keep the latest 5 images', maxImageCount: 5 }],
      emptyOnDelete: true, // 学習用: cdk destroy でイメージごと消す
      removalPolicy: RemovalPolicy.DESTROY,
    });

    // ④ イメージのビルド（CodeBuild。lib/image-build.ts）
    const image = new ImageBuild(this, 'ImageBuild', { namePrefix: project, repository, season: props.season });

    // ⑤ 「本日のおすすめ」（Parameter Store）と、2 つの IAM ロール
    const todayParam = new ssm.StringParameter(this, 'TodayParam', {
      parameterName: `/${project}/today`,
      stringValue: 'できたての よもぎだんご（CDK 版のおすすめ）',
    });
    // タスク実行ロール: ECS（Fargate）が、イメージの取得とログの送信に使う
    const executionRole = new iam.Role(this, 'ExecutionRole', {
      roleName: `${project}-task-execution-role`,
      assumedBy: new iam.ServicePrincipal('ecs-tasks.amazonaws.com'),
    });
    // タスクロール: コンテナの中のアプリが、AWS の API を呼ぶのに使う
    const taskRole = new iam.Role(this, 'TaskRole', {
      roleName: `${project}-task-role`,
      assumedBy: new iam.ServicePrincipal('ecs-tasks.amazonaws.com'),
    });
    todayParam.grantRead(taskRole);

    // ⑥ クラスター・ロググループ・タスク定義
    const cluster = new ecs.Cluster(this, 'Cluster', {
      clusterName: `${project}-cluster`,
      vpc,
      containerInsightsV2: ecs.ContainerInsights.DISABLED, // 費用がかかるので使わない
    });
    const webLogs = new logs.LogGroup(this, 'WebLogs', {
      logGroupName: `/ecs/${project}-web`,
      retention: logs.RetentionDays.ONE_WEEK,
      removalPolicy: RemovalPolicy.DESTROY,
    });
    const taskDef = new ecs.FargateTaskDefinition(this, 'TaskDef', {
      family: `${project}-web`,
      cpu: 256, // 0.25 vCPU
      memoryLimitMiB: 512, // 0.5 GB
      runtimePlatform: {
        cpuArchitecture: ecs.CpuArchitecture.X86_64, // ビルドした環境と同じ種類にする
        operatingSystemFamily: ecs.OperatingSystemFamily.LINUX,
      },
      executionRole,
      taskRole,
    });
    taskDef.addContainer('Web', {
      containerName: 'web',
      image: ecs.ContainerImage.fromEcrRepository(repository, image.imageTag),
      portMappings: [{ containerPort }],
      environment: { TODAY_PARAM: todayParam.parameterName },
      logging: ecs.LogDrivers.awsLogs({ logGroup: webLogs, streamPrefix: 'web' }),
    });

    // ⑦ ALB・ターゲットグループ（ターゲットタイプ ip）・リスナー
    const alb = new elbv2.ApplicationLoadBalancer(this, 'Alb', {
      loadBalancerName: `${project}-alb`,
      vpc,
      internetFacing: true,
      securityGroup: albSg,
    });
    const targetGroup = new elbv2.ApplicationTargetGroup(this, 'WebTg', {
      targetGroupName: `${project}-web-tg`,
      vpc,
      port: containerPort,
      protocol: elbv2.ApplicationProtocol.HTTP,
      targetType: elbv2.TargetType.IP, // ★ Fargate のタスクは IP アドレスで登録する
      healthCheck: {
        path: '/health',
        interval: Duration.seconds(10),
        timeout: Duration.seconds(5),
        healthyThresholdCount: 2,
        unhealthyThresholdCount: 3,
      },
      deregistrationDelay: Duration.seconds(30),
    });
    alb.addListener('Http', {
      port: 80,
      protocol: elbv2.ApplicationProtocol.HTTP,
      open: false, // SG は ② で自分で開けている
      defaultTargetGroups: [targetGroup],
    });

    // ⑧ サービス：タスクの数を保ち、ALB につなぎ、更新に失敗したら元に戻す
    const service = new ecs.FargateService(this, 'Service', {
      serviceName: `${project}-service`,
      cluster,
      taskDefinition: taskDef,
      desiredCount: props.minTasks,
      assignPublicIp: true, // NAT ゲートウェイがないので、ECR などへはパブリック IP で出る
      vpcSubnets: { subnetType: ec2.SubnetType.PUBLIC },
      securityGroups: [taskSg],
      minHealthyPercent: 100,
      maxHealthyPercent: 200,
      circuitBreaker: { enable: true, rollback: true },
      healthCheckGracePeriod: Duration.seconds(60),
    });
    service.attachToApplicationTargetGroup(targetGroup);
    service.node.addDependency(image.done); // イメージができてから、サービスを作る
    service.node.addDependency(executionRole); // イメージを取る権限が付いてから
    vpc.publicSubnets.forEach((s) => service.node.addDependency(s.internetConnectivityEstablished)); // 外への道ができてから

    // ⑨ サービスの Auto Scaling（CPU 使用率のターゲット追跡）
    const scaling = service.autoScaleTaskCount({ minCapacity: props.minTasks, maxCapacity: props.maxTasks });
    scaling.scaleOnCpuUtilization('CpuTracking', {
      policyName: `${project}-cpu-tracking`,
      targetUtilizationPercent: props.cpuTargetPercent,
      scaleOutCooldown: Duration.seconds(60),
      scaleInCooldown: Duration.seconds(120),
    });

    // ⑩ 出力
    new CfnOutput(this, 'SiteUrl', { value: `http://${alb.loadBalancerDnsName}` });
    new CfnOutput(this, 'ImageUri', { value: repository.repositoryUriForTag(image.imageTag) });
    new CfnOutput(this, 'WatchCommand', { value: `python3 watch.py http://${alb.loadBalancerDnsName}` });
    new CfnOutput(this, 'StatusCommand', { value: 'python3 status.py --cdk' });
  }
}
