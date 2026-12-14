import * as path from 'path';
import { CfnOutput, Duration, RemovalPolicy, Stack, StackProps } from 'aws-cdk-lib';
import { Construct } from 'constructs';
import * as applicationsignals from 'aws-cdk-lib/aws-applicationsignals';
import * as cloudwatch from 'aws-cdk-lib/aws-cloudwatch';
import * as cwActions from 'aws-cdk-lib/aws-cloudwatch-actions';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import * as ecs from 'aws-cdk-lib/aws-ecs';
import * as elbv2 from 'aws-cdk-lib/aws-elasticloadbalancingv2';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as servicediscovery from 'aws-cdk-lib/aws-servicediscovery';
import * as sns from 'aws-cdk-lib/aws-sns';
import * as subs from 'aws-cdk-lib/aws-sns-subscriptions';
import * as ssm from 'aws-cdk-lib/aws-ssm';
import { Experiments } from './experiments';
import { ImageBuild } from './image-build';

export interface ChaosDrillStackProps extends StackProps {
  /** 使う 2 つの AZ（fromLookup を使わないように、名前で指定する） */
  readonly availabilityZones: string[];
  /** 1 つのサービスあたりのタスクの数（改善前 1 → 改善後 2） */
  readonly tasksPerService: number;
  /** storefront のオートスケーリングを有効にするか（改善後） */
  readonly autoScaling: boolean;
  /** オートスケーリングの最大のタスクの数 */
  readonly maxTasks: number;
  /** アラームの通知先のメールアドレス（空なら、メールの購読を作らない） */
  readonly notifyEmail: string;
  /** Container Insights を有効にするか（費用がかかるので既定は無効） */
  readonly containerInsights: boolean;
}

type ServiceKey = 'storefront' | 'orders' | 'inventory';

export class ChaosDrillStack extends Stack {
  constructor(scope: Construct, id: string, props: ChaosDrillStackProps) {
    super(scope, id, props);

    const project = 'chaos-drill';
    const appDir = path.join(__dirname, '..', '..', 'app');
    const port = 8000;
    const namespaceName = 'drill.local';

    // ------------------------------------------------------------
    // ① VPC: 2 つの AZ に、ALB 用とタスク用のパブリックサブネット（NAT ゲートウェイは作らない）
    // ------------------------------------------------------------
    const vpc = new ec2.Vpc(this, 'Vpc', {
      vpcName: `${project}-vpc`,
      ipAddresses: ec2.IpAddresses.cidr('10.20.0.0/16'),
      availabilityZones: props.availabilityZones,
      natGateways: 0, // ★ 時間課金の NAT ゲートウェイを作らない
      subnetConfiguration: [
        // ALB だけを置く（AZ 障害の実験で、ALB まで止めないように分けておく）
        { name: 'edge', subnetType: ec2.SubnetType.PUBLIC, cidrMask: 24 },
        // Fargate のタスク（パブリック IP を持ち、ECR・DynamoDB・CloudWatch などへ直接出る）
        { name: 'app', subnetType: ec2.SubnetType.PUBLIC, cidrMask: 24 },
      ],
    });
    const appSubnets = vpc.selectSubnets({ subnetGroupName: 'app' });
    const edgeSubnets = vpc.selectSubnets({ subnetGroupName: 'edge' });

    // ------------------------------------------------------------
    // ② セキュリティグループ: インターネット → ALB → storefront → orders → inventory
    // ------------------------------------------------------------
    const albSg = new ec2.SecurityGroup(this, 'AlbSg', {
      vpc,
      securityGroupName: `${project}-alb`,
      description: 'ALB: HTTP 80 from the internet',
    });
    albSg.addIngressRule(ec2.Peer.anyIpv4(), ec2.Port.tcp(80), 'お店の入り口');

    const svcSg = new ec2.SecurityGroup(this, 'ServiceSg', {
      vpc,
      securityGroupName: `${project}-services`,
      description: 'Fargate tasks: from the ALB and from each other',
    });
    svcSg.addIngressRule(albSg, ec2.Port.tcp(port), 'ALB から storefront へ');
    svcSg.addIngressRule(svcSg, ec2.Port.tcp(port), 'サービスどうしの呼び出し');

    // ------------------------------------------------------------
    // ③ データと設定: DynamoDB のテーブル 2 つと、「わざと壊す」スイッチ（Parameter Store）
    // ------------------------------------------------------------
    const ordersTable = new dynamodb.TableV2(this, 'OrdersTable', {
      tableName: `${project}-orders`,
      partitionKey: { name: 'orderId', type: dynamodb.AttributeType.STRING },
      billing: dynamodb.Billing.onDemand(), // 使った分だけ（時間課金なし）
      timeToLiveAttribute: 'ttl',
      removalPolicy: RemovalPolicy.DESTROY,
    });
    const stockTable = new dynamodb.TableV2(this, 'StockTable', {
      tableName: `${project}-stock`,
      partitionKey: { name: 'pk', type: dynamodb.AttributeType.STRING },
      billing: dynamodb.Billing.onDemand(),
      timeToLiveAttribute: 'ttl',
      removalPolicy: RemovalPolicy.DESTROY,
    });

    // アプリが 10 秒ごとに読み直す設定。tools/switch.py で書き換える（cdk deploy では上書きされない）
    const faultsParam = new ssm.StringParameter(this, 'FaultsParam', {
      parameterName: `/${project}/faults`,
      description: 'Fault switches for the apps (changed by tools/switch.py)',
      stringValue: JSON.stringify({
        storefront: { latency_ms: 0, error_rate: 0 },
        orders: { latency_ms: 0, error_rate: 0, bug: false },
        inventory: { latency_ms: 0, error_rate: 0, db_pool_size: 10, db_hold_ms: 0 },
      }),
    });
    const resilienceParam = new ssm.StringParameter(this, 'ResilienceParam', {
      parameterName: `/${project}/resilience`,
      description: 'Resilience profile: before / after (changed by tools/switch.py)',
      stringValue: JSON.stringify({
        mode: 'before', timeout_s: 30, retries: 0, backoff_ms: 100,
        circuit_breaker: false, cb_failure_threshold: 5, cb_reset_s: 15, fallback: false,
      }),
    });

    // ------------------------------------------------------------
    // ④ アプリのイメージ（CodeBuild でビルド → ECR。lib/image-build.ts）
    // ------------------------------------------------------------
    const image = new ImageBuild(this, 'Image', { namePrefix: project, appDir });

    // ------------------------------------------------------------
    // ⑤ ALB とターゲットグループ（storefront だけが ALB の後ろにいる）
    // ------------------------------------------------------------
    const alb = new elbv2.ApplicationLoadBalancer(this, 'Alb', {
      loadBalancerName: `${project}-alb`,
      vpc,
      internetFacing: true,
      securityGroup: albSg,
      vpcSubnets: edgeSubnets,
    });
    const storefrontTg = new elbv2.ApplicationTargetGroup(this, 'StorefrontTg', {
      targetGroupName: `${project}-storefront`,
      vpc,
      port,
      protocol: elbv2.ApplicationProtocol.HTTP,
      targetType: elbv2.TargetType.IP, // Fargate（awsvpc）は IP で登録する
      healthCheck: {
        path: '/health',
        healthyHttpCodes: '200',
        interval: Duration.seconds(10),
        timeout: Duration.seconds(5),
        healthyThresholdCount: 2,
        unhealthyThresholdCount: 2, // 20 秒で「不調」と判断して、振り分けを止める
      },
      deregistrationDelay: Duration.seconds(10), // 学習用: 切り離しを速くする（既定は 300 秒）
    });
    alb.addListener('Http', {
      port: 80,
      protocol: elbv2.ApplicationProtocol.HTTP,
      open: false, // セキュリティグループは ② で自分で開けている
      defaultTargetGroups: [storefrontTg],
    });

    // ------------------------------------------------------------
    // ⑥ ECS クラスターと、サービスどうしが名前で呼び合うための Cloud Map（drill.local）
    // ------------------------------------------------------------
    const cluster = new ecs.Cluster(this, 'Cluster', {
      clusterName: `${project}-cluster`,
      vpc,
      containerInsightsV2: props.containerInsights ? ecs.ContainerInsights.ENABLED : ecs.ContainerInsights.DISABLED,
    });
    const namespace = new servicediscovery.PrivateDnsNamespace(this, 'Namespace', {
      name: namespaceName,
      vpc,
      description: 'orders.drill.local / inventory.drill.local',
    });

    // ------------------------------------------------------------
    // ⑦ IAM: タスクのロールと、FIS 用の SSM エージェントが使う「マネージドインスタンスのロール」
    // ------------------------------------------------------------
    // FIS の ECS アクションは、タスクを SSM のマネージドインスタンスとして登録してから、コマンドを送る
    const managedInstanceRole = new iam.Role(this, 'SsmManagedInstanceRole', {
      roleName: `${project}-ssm-managed-instance`,
      assumedBy: new iam.ServicePrincipal('ssm.amazonaws.com'),
      managedPolicies: [iam.ManagedPolicy.fromAwsManagedPolicyName('AmazonSSMManagedInstanceCore')],
      description: 'Role attached to ECS tasks registered as SSM managed instances (for FIS)',
    });
    managedInstanceRole.addToPolicy(new iam.PolicyStatement({
      actions: ['ssm:DeleteActivation', 'ssm:DeregisterManagedInstance'],
      resources: ['*'],
    }));

    const taskRole = new iam.Role(this, 'TaskRole', {
      roleName: `${project}-task`,
      assumedBy: new iam.ServicePrincipal('ecs-tasks.amazonaws.com'),
      // CloudWatch エージェント（サイドカー）が、トレースとメトリクスを送るため
      managedPolicies: [iam.ManagedPolicy.fromAwsManagedPolicyName('CloudWatchAgentServerPolicy')],
    });
    ordersTable.grantReadWriteData(taskRole);
    stockTable.grantReadWriteData(taskRole);
    faultsParam.grantRead(taskRole);
    resilienceParam.grantRead(taskRole);
    // SSM エージェントのサイドカーが、タスクを SSM に登録するため（FIS の ECS アクションの前提条件）
    taskRole.addToPolicy(new iam.PolicyStatement({
      actions: ['ssm:CreateActivation', 'ssm:AddTagsToResource'],
      resources: ['*'],
    }));
    taskRole.addToPolicy(new iam.PolicyStatement({
      actions: ['iam:PassRole'],
      resources: [managedInstanceRole.roleArn],
    }));

    // CloudWatch エージェントの設定: Application Signals のトレースとメトリクスを受け取って送る
    const cwAgentConfig = JSON.stringify({
      traces: { traces_collected: { application_signals: {} } },
      logs: { metrics_collected: { application_signals: {} } },
    });

    // ------------------------------------------------------------
    // ⑧ タスク定義: アプリ + CloudWatch エージェント + SSM エージェント（FIS 用）の 3 つのコンテナ
    // ------------------------------------------------------------
    const logGroups: Record<ServiceKey, logs.LogGroup> = {} as Record<ServiceKey, logs.LogGroup>;
    // サイドカー（CloudWatch エージェント・SSM エージェント）のログは、アプリのログと分けておく
    const sidecarLogs = new logs.LogGroup(this, 'SidecarLogs', {
      logGroupName: `/ecs/${project}/sidecars`,
      retention: logs.RetentionDays.ONE_WEEK,
      removalPolicy: RemovalPolicy.DESTROY,
    });
    const makeTaskDef = (key: ServiceKey, extraEnv: Record<string, string>): ecs.FargateTaskDefinition => {
      const taskDef = new ecs.FargateTaskDefinition(this, `${key}TaskDef`, {
        family: `${project}-${key}`,
        cpu: 512, // 0.5 vCPU
        memoryLimitMiB: 1024,
        runtimePlatform: {
          cpuArchitecture: ecs.CpuArchitecture.X86_64,
          operatingSystemFamily: ecs.OperatingSystemFamily.LINUX,
        },
        taskRole,
        pidMode: ecs.PidMode.TASK, // FIS のネットワークの障害に必要（タスクの中でプロセスを共有）
        enableFaultInjection: true, // ★ ECS の障害注入の API を使えるようにする（Fargate のネットワークの障害に必要）
      });

      const appLogs = new logs.LogGroup(this, `${key}Logs`, {
        logGroupName: `/ecs/${project}/${key}`,
        retention: logs.RetentionDays.ONE_WEEK,
        removalPolicy: RemovalPolicy.DESTROY,
      });
      logGroups[key] = appLogs;

      // (a) アプリのコンテナ（3 つのサービスで同じイメージ。SERVICE_ROLE で役割が変わる）
      const app = taskDef.addContainer('app', {
        containerName: 'app',
        // ④ でビルドしたイメージ（fromEcrRepository にすると、ECR から取ってくる権限も付く）
        image: ecs.ContainerImage.fromEcrRepository(image.repository, image.imageTag),
        essential: true,
        portMappings: [{ containerPort: port, name: 'http' }],
        environment: {
          SERVICE_ROLE: key,
          FAULTS_PARAM: faultsParam.parameterName,
          RESILIENCE_PARAM: resilienceParam.parameterName,
          ORDERS_TABLE: ordersTable.tableName,
          STOCK_TABLE: stockTable.tableName,
          ...extraEnv,
          // ★ ADOT（OpenTelemetry）の設定: Application Signals にトレースとメトリクスを送る
          OTEL_RESOURCE_ATTRIBUTES: `service.name=${key},deployment.environment=${project},aws.log.group.names=${appLogs.logGroupName}`,
          OTEL_AWS_APPLICATION_SIGNALS_ENABLED: 'true',
          OTEL_AWS_APPLICATION_SIGNALS_EXPORTER_ENDPOINT: 'http://localhost:4316/v1/metrics',
          OTEL_EXPORTER_OTLP_PROTOCOL: 'http/protobuf',
          OTEL_EXPORTER_OTLP_TRACES_ENDPOINT: 'http://localhost:4316/v1/traces',
          OTEL_TRACES_SAMPLER: 'xray',
          OTEL_TRACES_SAMPLER_ARG: 'endpoint=http://localhost:2000',
          OTEL_PROPAGATORS: 'tracecontext,baggage,xray',
          OTEL_PYTHON_DISTRO: 'aws_distro',
          OTEL_PYTHON_CONFIGURATOR: 'aws_configurator',
          OTEL_METRICS_EXPORTER: 'none',
          OTEL_LOGS_EXPORTER: 'none',
          OTEL_PYTHON_FASTAPI_EXCLUDED_URLS: 'health', // ヘルスチェックはトレースしない
        },
        logging: ecs.LogDrivers.awsLogs({ logGroup: appLogs, streamPrefix: 'app' }),
        // コンテナのヘルスチェック: 失敗が続くと、ECS がタスクを入れ替える（自動復旧）
        healthCheck: {
          command: ['CMD-SHELL', `python -c "import urllib.request; urllib.request.urlopen('http://localhost:${port}/health', timeout=3)" || exit 1`],
          interval: Duration.seconds(10),
          timeout: Duration.seconds(5),
          retries: 3,
          startPeriod: Duration.seconds(30),
        },
      });

      // (b) CloudWatch エージェント（サイドカー）: アプリから受け取ったトレース・メトリクスを送る
      const agent = taskDef.addContainer('cwagent', {
        containerName: 'ecs-cwagent',
        // 学習用に latest を使う。本番ではバージョンを固定する
        image: ecs.ContainerImage.fromRegistry('public.ecr.aws/cloudwatch-agent/cloudwatch-agent:latest'),
        essential: false,
        environment: { CW_CONFIG_CONTENT: cwAgentConfig },
        logging: ecs.LogDrivers.awsLogs({ logGroup: sidecarLogs, streamPrefix: `${key}-cwagent` }),
      });
      // エージェントが先に起動してから、アプリを起動する（起動直後のトレースを取りこぼさない）
      app.addContainerDependencies({ container: agent, condition: ecs.ContainerDependencyCondition.START });

      // (c) SSM エージェント（サイドカー）: FIS の CPU 負荷・ネットワークの障害のために、タスクを SSM に登録する
      //     スクリプトは AWS FIS のユーザーガイドのもの（起動時にパッケージを入れるので、起動に 1〜2 分かかる）
      taskDef.addContainer('ssmagent', {
        containerName: 'amazon-ssm-agent',
        image: ecs.ContainerImage.fromRegistry('public.ecr.aws/amazon-ssm-agent/amazon-ssm-agent:latest'),
        essential: false,
        entryPoint: [],
        command: ['/bin/bash', '-c', SSM_AGENT_SCRIPT],
        environment: { MANAGED_INSTANCE_ROLE_NAME: managedInstanceRole.roleName },
        logging: ecs.LogDrivers.awsLogs({ logGroup: sidecarLogs, streamPrefix: `${key}-ssmagent` }),
      });
      return taskDef;
    };

    // ------------------------------------------------------------
    // ⑨ ECS サービス（3 つ）: 2 つの AZ にばらまく・壊れたら入れ替える・Cloud Map に登録する
    // ------------------------------------------------------------
    const makeService = (key: ServiceKey, taskDef: ecs.FargateTaskDefinition): ecs.FargateService => {
      const service = new ecs.FargateService(this, `${key}Service`, {
        serviceName: `${project}-${key}`,
        cluster,
        taskDefinition: taskDef,
        desiredCount: props.tasksPerService, // ★ 改善前 1 → 改善後 2（07 章）
        // NAT ゲートウェイを使わず、パブリックサブネット + パブリック IP で外に出る
        assignPublicIp: true,
        vpcSubnets: appSubnets,
        securityGroups: [svcSg],
        minHealthyPercent: 100,
        maxHealthyPercent: 200,
        circuitBreaker: { enable: true, rollback: true }, // 新しいタスクが起動しない版は、自動で元に戻す
        cloudMapOptions: {
          name: key, // → orders.drill.local のような名前で呼べる
          cloudMapNamespace: namespace,
          dnsRecordType: servicediscovery.DnsRecordType.A,
          dnsTtl: Duration.seconds(10),
        },
        enableECSManagedTags: true,
        propagateTags: ecs.PropagatedTagSource.SERVICE,
      });
      service.node.addDependency(image);
      return service;
    };

    const ordersUrl = `http://orders.${namespaceName}:${port}`;
    const inventoryUrl = `http://inventory.${namespaceName}:${port}`;
    const services: Record<ServiceKey, ecs.FargateService> = {
      inventory: makeService('inventory', makeTaskDef('inventory', {})),
      orders: makeService('orders', makeTaskDef('orders', { INVENTORY_URL: inventoryUrl })),
      storefront: makeService('storefront', makeTaskDef('storefront', { ORDERS_URL: ordersUrl, INVENTORY_URL: inventoryUrl })),
    };
    services.storefront.attachToApplicationTargetGroup(storefrontTg);
    services.storefront.node.addDependency(services.orders, services.inventory);

    if (props.autoScaling) {
      // ★ 改善後: storefront の CPU 使用率が 50% を超えたら、タスクを増やす（07 章）
      const scaling = services.storefront.autoScaleTaskCount({
        minCapacity: props.tasksPerService,
        maxCapacity: Math.max(props.maxTasks, props.tasksPerService),
      });
      scaling.scaleOnCpuUtilization('CpuScaling', {
        targetUtilizationPercent: 50,
        scaleOutCooldown: Duration.seconds(60),
        scaleInCooldown: Duration.seconds(180),
      });
    }

    // ------------------------------------------------------------
    // ⑩ 通知（SNS）とアラーム: 「お客さんから見て困っているか」を見張る
    // ------------------------------------------------------------
    const topic = new sns.Topic(this, 'AlertTopic', { topicName: `${project}-alerts`, displayName: 'chaos-drill alerts' });
    if (props.notifyEmail) {
      topic.addSubscription(new subs.EmailSubscription(props.notifyEmail));
    }
    const notify = new cwActions.SnsAction(topic);

    const albMetric = (metricName: string, statistic: string) =>
      new cloudwatch.Metric({
        namespace: 'AWS/ApplicationELB',
        metricName,
        dimensionsMap: { LoadBalancer: alb.loadBalancerFullName },
        statistic,
        period: Duration.minutes(1),
      });
    // エラー率（%）= (ALB が返した 5xx + タスクが返した 5xx) ÷ リクエスト数 × 100
    const errorRate = new cloudwatch.MathExpression({
      expression: 'IF(req > 0, 100 * (FILL(elb5xx, 0) + FILL(target5xx, 0)) / req, 0)',
      usingMetrics: {
        req: albMetric('RequestCount', 'Sum'),
        elb5xx: albMetric('HTTPCode_ELB_5XX_Count', 'Sum'),
        target5xx: albMetric('HTTPCode_Target_5XX_Count', 'Sum'),
      },
      label: 'エラー率（%）',
      period: Duration.minutes(1),
    });
    const latencyP95 = albMetric('TargetResponseTime', 'p95');

    const errorAlarm = new cloudwatch.Alarm(this, 'ErrorRateAlarm', {
      alarmName: `${project}-error-rate`,
      alarmDescription: 'お店のエラー率が 5% を超えています（2 分続いた）',
      metric: errorRate,
      threshold: 5,
      comparisonOperator: cloudwatch.ComparisonOperator.GREATER_THAN_THRESHOLD,
      evaluationPeriods: 2,
      datapointsToAlarm: 2,
      treatMissingData: cloudwatch.TreatMissingData.NOT_BREACHING,
    });
    const latencyAlarm = new cloudwatch.Alarm(this, 'LatencyAlarm', {
      alarmName: `${project}-latency-p95`,
      alarmDescription: 'お店の応答時間（p95）が 1 秒を超えています（2 分続いた）',
      metric: latencyP95,
      threshold: 1,
      comparisonOperator: cloudwatch.ComparisonOperator.GREATER_THAN_THRESHOLD,
      evaluationPeriods: 2,
      datapointsToAlarm: 2,
      treatMissingData: cloudwatch.TreatMissingData.NOT_BREACHING,
    });
    const unhealthyAlarm = new cloudwatch.Alarm(this, 'NoHealthyHostAlarm', {
      alarmName: `${project}-no-healthy-storefront`,
      alarmDescription: 'ALB の後ろに、元気な storefront のタスクが 1 つもありません',
      metric: storefrontTg.metrics.healthyHostCount({ period: Duration.minutes(1), statistic: 'Minimum' }),
      threshold: 1,
      comparisonOperator: cloudwatch.ComparisonOperator.LESS_THAN_THRESHOLD,
      evaluationPeriods: 1,
      treatMissingData: cloudwatch.TreatMissingData.BREACHING,
    });
    for (const alarm of [errorAlarm, latencyAlarm, unhealthyAlarm]) {
      alarm.addAlarmAction(notify);
      alarm.addOkAction(notify);
    }

    // FIS の停止条件（安全装置）: エラー率 80% 以上が 3 分続いたら、実験を止める
    const guardAlarm = new cloudwatch.Alarm(this, 'GuardAlarm', {
      alarmName: `${project}-fis-guard`,
      alarmDescription: 'FIS の停止条件: エラー率 80% 以上が 3 分続いた（実験を止める）',
      metric: errorRate,
      threshold: 80,
      comparisonOperator: cloudwatch.ComparisonOperator.GREATER_THAN_OR_EQUAL_TO_THRESHOLD,
      evaluationPeriods: 3,
      datapointsToAlarm: 3,
      treatMissingData: cloudwatch.TreatMissingData.NOT_BREACHING,
    });
    guardAlarm.addAlarmAction(notify);

    // ------------------------------------------------------------
    // ⑪ ダッシュボード: 平常時と障害時を同じ画面で見比べる
    // ------------------------------------------------------------
    const ecsMetric = (key: ServiceKey, metricName: string) =>
      new cloudwatch.Metric({
        namespace: 'AWS/ECS',
        metricName,
        dimensionsMap: { ClusterName: cluster.clusterName, ServiceName: services[key].serviceName },
        statistic: 'Average',
        period: Duration.minutes(1),
        label: key,
      });
    const dashboard = new cloudwatch.Dashboard(this, 'Dashboard', {
      dashboardName: project,
      defaultInterval: Duration.hours(1),
    });
    dashboard.addWidgets(
      new cloudwatch.AlarmStatusWidget({
        title: 'アラーム',
        alarms: [errorAlarm, latencyAlarm, unhealthyAlarm, guardAlarm],
        width: 24,
        height: 3,
      }),
    );
    dashboard.addWidgets(
      new cloudwatch.GraphWidget({
        title: 'リクエスト数（1 分あたり）',
        left: [albMetric('RequestCount', 'Sum')],
        width: 8,
      }),
      new cloudwatch.GraphWidget({
        title: 'エラー率（%）',
        left: [errorRate],
        leftAnnotations: [{ value: 5, label: 'アラーム', color: '#DC2626' }],
        width: 8,
      }),
      new cloudwatch.GraphWidget({
        title: '応答時間（秒）',
        left: [
          albMetric('TargetResponseTime', 'p50').with({ label: 'p50' }),
          albMetric('TargetResponseTime', 'p95').with({ label: 'p95' }),
          albMetric('TargetResponseTime', 'p99').with({ label: 'p99' }),
        ],
        leftAnnotations: [{ value: 1, label: 'p95 のアラーム', color: '#DC2626' }],
        width: 8,
      }),
    );
    dashboard.addWidgets(
      new cloudwatch.GraphWidget({
        title: '元気な storefront のタスク（ALB から見て）',
        left: [
          storefrontTg.metrics.healthyHostCount({ period: Duration.minutes(1), statistic: 'Minimum', label: '元気' }),
          storefrontTg.metrics.unhealthyHostCount({ period: Duration.minutes(1), statistic: 'Maximum', label: '不調' }),
        ],
        width: 8,
      }),
      new cloudwatch.GraphWidget({
        title: 'CPU 使用率（%）',
        left: (['storefront', 'orders', 'inventory'] as ServiceKey[]).map((k) => ecsMetric(k, 'CPUUtilization')),
        width: 8,
      }),
      new cloudwatch.GraphWidget({
        title: 'メモリ使用率（%）',
        left: (['storefront', 'orders', 'inventory'] as ServiceKey[]).map((k) => ecsMetric(k, 'MemoryUtilization')),
        width: 8,
      }),
    );

    // ------------------------------------------------------------
    // ⑫ Application Signals を、このアカウント・リージョンで有効にする（サービスリンクロールを作る）
    // ------------------------------------------------------------
    new applicationsignals.CfnDiscovery(this, 'AppSignalsDiscovery', {});

    // ------------------------------------------------------------
    // ⑬ AWS FIS の実験テンプレート（lib/experiments.ts）
    // ------------------------------------------------------------
    const experiments = new Experiments(this, 'Experiments', {
      namePrefix: project,
      clusterName: cluster.clusterName,
      serviceNames: {
        storefront: services.storefront.serviceName,
        orders: services.orders.serviceName,
        inventory: services.inventory.serviceName,
      },
      azSubnet: appSubnets.subnets[0],
      guardAlarm,
    });

    // ------------------------------------------------------------
    // ⑭ ランブック（SSM Automation）: サービスのタスクを、新しいものに入れ替える
    // ------------------------------------------------------------
    const runbook = new ssm.CfnDocument(this, 'RestartRunbook', {
      name: `${project}-RestartService`,
      documentType: 'Automation',
      documentFormat: 'YAML',
      updateMethod: 'NewVersion',
      content: {
        schemaVersion: '0.3',
        description: 'chaos-drill のサービスのタスクを、すべて新しいタスクに入れ替える（ランブックの例）',
        assumeRole: '{{ AutomationAssumeRole }}',
        parameters: {
          ServiceName: {
            type: 'String',
            description: '入れ替えるサービス',
            allowedValues: Object.values(services).map((s) => s.serviceName),
          },
          AutomationAssumeRole: {
            type: 'String',
            description: '（任意）実行に使う IAM ロール。空なら、実行した人の権限で動く',
            default: '',
          },
        },
        mainSteps: [
          {
            name: 'RecordBefore',
            action: 'aws:executeAwsApi',
            description: '入れ替える前の様子を記録する',
            inputs: { Service: 'ecs', Api: 'DescribeServices', cluster: cluster.clusterName, services: ['{{ ServiceName }}'] },
            outputs: [{ Name: 'RunningCount', Selector: '$.services[0].runningCount', Type: 'Integer' }],
          },
          {
            name: 'ForceNewDeployment',
            action: 'aws:executeAwsApi',
            description: '新しいタスクを起動し、古いタスクと入れ替える',
            inputs: { Service: 'ecs', Api: 'UpdateService', cluster: cluster.clusterName, service: '{{ ServiceName }}', forceNewDeployment: true },
          },
          {
            name: 'WaitForCompleted',
            action: 'aws:waitForAwsResourceProperty',
            description: '入れ替えが終わるまで待つ（最大 15 分）',
            timeoutSeconds: 900,
            inputs: {
              Service: 'ecs', Api: 'DescribeServices', cluster: cluster.clusterName, services: ['{{ ServiceName }}'],
              PropertySelector: '$.services[0].deployments[0].rolloutState',
              DesiredValues: ['COMPLETED'],
            },
          },
        ],
      },
    });

    // ------------------------------------------------------------
    // ⑮ 出力（tools/ のスクリプトが読む）
    // ------------------------------------------------------------
    new CfnOutput(this, 'ShopUrl', { value: `http://${alb.loadBalancerDnsName}` });
    new CfnOutput(this, 'ClusterName', { value: cluster.clusterName });
    new CfnOutput(this, 'StorefrontService', { value: services.storefront.serviceName });
    new CfnOutput(this, 'OrdersService', { value: services.orders.serviceName });
    new CfnOutput(this, 'InventoryService', { value: services.inventory.serviceName });
    new CfnOutput(this, 'ImageUri', { value: image.imageUri });
    new CfnOutput(this, 'FaultsParamName', { value: faultsParam.parameterName });
    new CfnOutput(this, 'ResilienceParamName', { value: resilienceParam.parameterName });
    new CfnOutput(this, 'AlertTopicArn', { value: topic.topicArn });
    new CfnOutput(this, 'GuardAlarmName', { value: guardAlarm.alarmName });
    new CfnOutput(this, 'AlarmNames', { value: [errorAlarm, latencyAlarm, unhealthyAlarm].map((a) => a.alarmName).join(',') });
    new CfnOutput(this, 'DashboardName', { value: dashboard.dashboardName });
    new CfnOutput(this, 'FisLogGroup', { value: experiments.logGroup.logGroupName });
    new CfnOutput(this, 'RunbookName', { value: runbook.ref });
    new CfnOutput(this, 'AzExperimentZone', { value: appSubnets.subnets[0].availabilityZone });
    for (const [name, templateId] of Object.entries(experiments.templateIds)) {
      new CfnOutput(this, `Experiment${name.replace(/(^|-)(\w)/g, (_m, _d, c: string) => c.toUpperCase())}`, {
        value: templateId,
        description: `FIS experiment template: ${name}`,
      });
    }
    for (const key of Object.keys(logGroups) as ServiceKey[]) {
      new CfnOutput(this, `${key}LogGroup`, { value: logGroups[key].logGroupName });
    }
  }
}

/**
 * FIS の ECS アクションのための、SSM エージェントの起動スクリプト（AWS FIS ユーザーガイドのものと同じ）
 * - タスクのメタデータから AZ とタスクの ARN を読み、SSM のハイブリッドアクティベーションで登録する
 * - タスクが止まるときに、登録を消す
 */
const SSM_AGENT_SCRIPT = [
  'set -e; dnf upgrade -y; dnf install jq procps awscli -y;',
  'term_handler() { echo "Deleting SSM activation $ACTIVATION_ID"; if ! aws ssm delete-activation --activation-id $ACTIVATION_ID --region $ECS_TASK_REGION; then echo "SSM activation $ACTIVATION_ID failed to be deleted" 1>&2; fi; MANAGED_INSTANCE_ID=$(jq -e -r .ManagedInstanceID /var/lib/amazon/ssm/registration); echo "Deregistering SSM Managed Instance $MANAGED_INSTANCE_ID"; if ! aws ssm deregister-managed-instance --instance-id $MANAGED_INSTANCE_ID --region $ECS_TASK_REGION; then echo "SSM Managed Instance $MANAGED_INSTANCE_ID failed to be deregistered" 1>&2; fi; kill -SIGTERM $SSM_AGENT_PID; };',
  'trap term_handler SIGTERM SIGINT;',
  'if [[ -z $MANAGED_INSTANCE_ROLE_NAME ]]; then echo "Environment variable MANAGED_INSTANCE_ROLE_NAME not set, exiting" 1>&2; exit 1; fi;',
  'if ! ps ax | grep amazon-ssm-agent | grep -v grep > /dev/null; then',
  'if [[ -n $ECS_CONTAINER_METADATA_URI_V4 ]] ; then echo "Found ECS Container Metadata, running activation with metadata";',
  'TASK_METADATA=$(curl "$ECS_CONTAINER_METADATA_URI_V4/task");',
  "ECS_TASK_AVAILABILITY_ZONE=$(echo $TASK_METADATA | jq -e -r '.AvailabilityZone');",
  "ECS_TASK_ARN=$(echo $TASK_METADATA | jq -e -r '.TaskARN');",
  "ECS_TASK_REGION=$(echo $ECS_TASK_AVAILABILITY_ZONE | sed 's/.$//');",
  "ECS_TASK_AVAILABILITY_ZONE_REGEX='^(af|ap|ca|cn|eu|me|sa|us|us-gov)-(central|north|(north(east|west))|south|south(east|west)|east|west)-[0-9]{1}[a-z]{1}$';",
  'if ! [[ $ECS_TASK_AVAILABILITY_ZONE =~ $ECS_TASK_AVAILABILITY_ZONE_REGEX ]]; then echo "Error extracting Availability Zone from ECS Container Metadata, exiting" 1>&2; exit 1; fi;',
  "ECS_TASK_ARN_REGEX='^arn:(aws|aws-cn|aws-us-gov):ecs:[a-z0-9-]+:[0-9]{12}:task/[a-zA-Z0-9_-]+/[a-zA-Z0-9]+$';",
  'if ! [[ $ECS_TASK_ARN =~ $ECS_TASK_ARN_REGEX ]]; then echo "Error extracting Task ARN from ECS Container Metadata, exiting" 1>&2; exit 1; fi;',
  'CREATE_ACTIVATION_OUTPUT=$(aws ssm create-activation --iam-role $MANAGED_INSTANCE_ROLE_NAME --tags Key=ECS_TASK_AVAILABILITY_ZONE,Value=$ECS_TASK_AVAILABILITY_ZONE Key=ECS_TASK_ARN,Value=$ECS_TASK_ARN Key=FAULT_INJECTION_SIDECAR,Value=true --region $ECS_TASK_REGION);',
  'ACTIVATION_CODE=$(echo $CREATE_ACTIVATION_OUTPUT | jq -e -r .ActivationCode);',
  'ACTIVATION_ID=$(echo $CREATE_ACTIVATION_OUTPUT | jq -e -r .ActivationId);',
  'if ! amazon-ssm-agent -register -code $ACTIVATION_CODE -id $ACTIVATION_ID -region $ECS_TASK_REGION; then echo "Failed to register with AWS Systems Manager (SSM), exiting" 1>&2; exit 1; fi;',
  'amazon-ssm-agent & SSM_AGENT_PID=$!; wait $SSM_AGENT_PID;',
  'else echo "ECS Container Metadata not found, exiting" 1>&2; exit 1; fi;',
  'else echo "SSM agent is already running, exiting" 1>&2; exit 1; fi',
].join(' ');
