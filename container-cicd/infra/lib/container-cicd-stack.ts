import * as path from 'path';
import { CfnOutput, Duration, RemovalPolicy, Stack, StackProps } from 'aws-cdk-lib';
import { Construct } from 'constructs';
import * as cloudwatch from 'aws-cdk-lib/aws-cloudwatch';
import * as codebuild from 'aws-cdk-lib/aws-codebuild';
import * as codecommit from 'aws-cdk-lib/aws-codecommit';
import * as codepipeline from 'aws-cdk-lib/aws-codepipeline';
import * as cpactions from 'aws-cdk-lib/aws-codepipeline-actions';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import * as ecr from 'aws-cdk-lib/aws-ecr';
import * as ecs from 'aws-cdk-lib/aws-ecs';
import * as elasticache from 'aws-cdk-lib/aws-elasticache';
import * as elbv2 from 'aws-cdk-lib/aws-elasticloadbalancingv2';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as rds from 'aws-cdk-lib/aws-rds';
import * as s3 from 'aws-cdk-lib/aws-s3';
import * as s3assets from 'aws-cdk-lib/aws-s3-assets';
import { FirstImage } from './first-image';

export interface ContainerCicdStackProps extends StackProps {
  /** 使う 2 つの AZ（fromLookup を使わないように、名前で指定する） */
  readonly availabilityZones: string[];
  /** パイプラインが見るブランチ */
  readonly branch: string;
  /** ふだん動かすタスクの数（オートスケーリングの最小） */
  readonly desiredCount: number;
  /** オートスケーリングの最大 */
  readonly maxCount: number;
  /** CPU 使用率の目標（ターゲット追跡） */
  readonly cpuTargetPercent: number;
  /** ブルー/グリーンのベイク時間（分） */
  readonly bakeTimeMinutes: number;
  /** テスト用のリスナーで確かめるまで待つ時間（秒）。ライフサイクルフックが使う */
  readonly testWindowSeconds: number;
  /** Aurora の最大 ACU */
  readonly dbMaxAcu: number;
  /** Container Insights を有効にするか（費用がかかるので既定は無効） */
  readonly containerInsights: boolean;
}

export class ContainerCicdStack extends Stack {
  constructor(scope: Construct, id: string, props: ContainerCicdStackProps) {
    super(scope, id, props);

    const project = 'container-cicd';
    const appDir = path.join(__dirname, '..', '..', 'app');
    const lambdaDir = path.join(__dirname, '..', '..', 'lambda');
    const containerName = 'app';
    const containerPort = 8000;

    // ------------------------------------------------------------
    // ① VPC: 2 つの AZ に、パブリックサブネットと分離サブネット（NAT ゲートウェイは作らない）
    // ------------------------------------------------------------
    const vpc = new ec2.Vpc(this, 'Vpc', {
      vpcName: `${project}-vpc`,
      ipAddresses: ec2.IpAddresses.cidr('10.0.0.0/16'),
      availabilityZones: props.availabilityZones,
      natGateways: 0, // ★ 時間課金の NAT ゲートウェイを作らない
      subnetConfiguration: [
        // ALB と Fargate のタスク（パブリック IP を持ち、ECR などへ直接出る）
        { name: 'public', subnetType: ec2.SubnetType.PUBLIC, cidrMask: 24 },
        // Aurora と ElastiCache（インターネットへの出入り口がない）
        { name: 'data', subnetType: ec2.SubnetType.PRIVATE_ISOLATED, cidrMask: 24 },
      ],
    });

    // ------------------------------------------------------------
    // ② セキュリティグループの連鎖: インターネット → ALB → タスク → DB / キャッシュ
    // ------------------------------------------------------------
    const albSg = new ec2.SecurityGroup(this, 'AlbSg', {
      vpc,
      securityGroupName: `${project}-alb`,
      description: 'ALB: HTTP 80 (production) and 8080 (test listener) from the internet',
    });
    albSg.addIngressRule(ec2.Peer.anyIpv4(), ec2.Port.tcp(80), '本番のリスナー');
    // 学習用: テスト用のリスナーもどこからでも開ける。本番では社内の IP などに絞る
    albSg.addIngressRule(ec2.Peer.anyIpv4(), ec2.Port.tcp(8080), 'テスト用のリスナー');

    const appSg = new ec2.SecurityGroup(this, 'AppSg', {
      vpc,
      securityGroupName: `${project}-app`,
      description: 'Fargate tasks: only from the ALB',
    });
    appSg.addIngressRule(albSg, ec2.Port.tcp(containerPort), 'ALB からだけ受け付ける');

    const dbSg = new ec2.SecurityGroup(this, 'DbSg', {
      vpc,
      securityGroupName: `${project}-db`,
      description: 'Aurora: only from the tasks',
      allowAllOutbound: false,
    });
    dbSg.addIngressRule(appSg, ec2.Port.tcp(5432), 'タスクからだけ受け付ける');

    const cacheSg = new ec2.SecurityGroup(this, 'CacheSg', {
      vpc,
      securityGroupName: `${project}-cache`,
      description: 'ElastiCache: only from the tasks',
      allowAllOutbound: false,
    });
    cacheSg.addIngressRule(appSg, ec2.Port.tcpRange(6379, 6380), 'タスクからだけ受け付ける');

    // ------------------------------------------------------------
    // ③ Aurora Serverless v2（PostgreSQL）: 最小 0 ACU で、使わないと自動で一時停止する
    // ------------------------------------------------------------
    const db = new rds.DatabaseCluster(this, 'Db', {
      clusterIdentifier: `${project}-db`,
      engine: rds.DatabaseClusterEngine.auroraPostgres({ version: rds.AuroraPostgresEngineVersion.VER_17_7 }),
      writer: rds.ClusterInstance.serverlessV2('writer', { publiclyAccessible: false }),
      serverlessV2MinCapacity: 0, // ★ 0 ACU = 自動の一時停止を有効にする
      serverlessV2MaxCapacity: props.dbMaxAcu,
      serverlessV2AutoPauseDuration: Duration.minutes(10), // 10 分だれも接続しなければ一時停止
      // ユーザー名は固定、パスワードは Secrets Manager が作る（コードにもテンプレートにも書かない）
      credentials: rds.Credentials.fromGeneratedSecret('mogiten_app'),
      defaultDatabaseName: 'mogiten',
      vpc,
      vpcSubnets: { subnetType: ec2.SubnetType.PRIVATE_ISOLATED },
      securityGroups: [dbSg],
      enableDataApi: true, // コンソールのクエリエディタと tools/orders.py から SQL を実行できる
      storageEncrypted: true,
      backup: { retention: Duration.days(1) },
      deletionProtection: false,
      removalPolicy: RemovalPolicy.DESTROY, // 学習用: スナップショットを残さずに消す
    });
    const dbSecret = db.secret!;

    // ------------------------------------------------------------
    // ④ ElastiCache Serverless（Valkey）: 呼び出し番号のカウンターと、ボードのキャッシュ
    // ------------------------------------------------------------
    const cache = new elasticache.CfnServerlessCache(this, 'Cache', {
      serverlessCacheName: `${project}-cache`,
      engine: 'valkey',
      majorEngineVersion: '8',
      description: 'Ticket counter and board cache',
      subnetIds: vpc.isolatedSubnets.map((s) => s.subnetId),
      securityGroupIds: [cacheSg.securityGroupId],
      // 使いすぎの上限（データ 1 GB・1 秒あたり 5,000 ECPU）
      cacheUsageLimits: {
        dataStorage: { maximum: 1, unit: 'GB' },
        ecpuPerSecond: { maximum: 5000 },
      },
    });
    cache.applyRemovalPolicy(RemovalPolicy.DESTROY);

    // ------------------------------------------------------------
    // ⑤ ソース（CodeCommit）とイメージの置き場（ECR）
    // ------------------------------------------------------------
    // app/ フォルダの中身を、最初のコミットとしてリポジトリに入れる（Docker 不要の S3 アセット）
    const appSource = new s3assets.Asset(this, 'AppSource', {
      path: appDir,
      exclude: ['.venv', '**/__pycache__', '.pytest_cache', '**/*.pyc'],
    });
    const sourceRepo = new codecommit.Repository(this, 'SourceRepo', {
      repositoryName: `${project}-app`,
      description: 'Festival food-stall ordering app (container-cicd handson)',
      code: codecommit.Code.fromAsset(appSource, props.branch),
    });
    sourceRepo.applyRemovalPolicy(RemovalPolicy.DESTROY); // 学習用: cdk destroy でリポジトリごと消す

    const imageRepo = new ecr.Repository(this, 'ImageRepo', {
      repositoryName: `${project}-app`,
      imageScanOnPush: true, // push したら脆弱性のスキャン（ベーシックスキャン）をする
      imageTagMutability: ecr.TagMutability.IMMUTABLE, // 同じタグで上書きさせない
      lifecycleRules: [
        { rulePriority: 1, description: 'タグのないイメージは 1 日で消す', tagStatus: ecr.TagStatus.UNTAGGED, maxImageAge: Duration.days(1) },
        { rulePriority: 2, description: '新しい 10 個だけ残す', tagStatus: ecr.TagStatus.ANY, maxImageCount: 10 },
      ],
      emptyOnDelete: true, // 学習用: cdk destroy でイメージごと消す
      removalPolicy: RemovalPolicy.DESTROY,
    });

    // ------------------------------------------------------------
    // ⑥ CodeBuild: テスト → イメージのビルド → ECR へ push（手順はリポジトリの buildspec.yml）
    // ------------------------------------------------------------
    const buildLogs = new logs.LogGroup(this, 'BuildLogs', {
      logGroupName: `/aws/codebuild/${project}-build`,
      retention: logs.RetentionDays.ONE_WEEK,
      removalPolicy: RemovalPolicy.DESTROY,
    });
    const buildProject = new codebuild.PipelineProject(this, 'Build', {
      projectName: `${project}-build`,
      description: 'Run tests, build the container image and push it to ECR',
      environment: {
        // Fargate のタスクと同じ arm64（Graviton）でビルドする
        buildImage: codebuild.LinuxArmBuildImage.AMAZON_LINUX_2023_STANDARD_3_0,
        computeType: codebuild.ComputeType.SMALL,
        privileged: true, // docker build を動かすために必要
      },
      environmentVariables: {
        REPOSITORY_URI: { value: imageRepo.repositoryUri },
        CONTAINER_NAME: { value: containerName },
      },
      buildSpec: codebuild.BuildSpec.fromSourceFilename('buildspec.yml'),
      cache: codebuild.Cache.local(codebuild.LocalCacheMode.DOCKER_LAYER),
      logging: { cloudWatch: { logGroup: buildLogs } },
      timeout: Duration.minutes(20),
    });
    imageRepo.grantPullPush(buildProject);
    sourceRepo.grantPull(buildProject); // 初回のビルド（⑦）は CodeCommit から直接読む

    // ------------------------------------------------------------
    // ⑦ 初回のイメージ: cdk deploy の途中で CodeBuild を 1 回動かして待つ（lib/first-image.ts）
    // ------------------------------------------------------------
    const firstImage = new FirstImage(this, 'FirstImage', {
      namePrefix: project,
      project: buildProject,
      repository: sourceRepo,
      branch: props.branch,
    });

    // ------------------------------------------------------------
    // ⑧ ALB: 本番のリスナー（:80）・テスト用のリスナー（:8080）、ブルーとグリーンのターゲットグループ
    // ------------------------------------------------------------
    const alb = new elbv2.ApplicationLoadBalancer(this, 'Alb', {
      loadBalancerName: `${project}-alb`,
      vpc,
      internetFacing: true,
      securityGroup: albSg,
      vpcSubnets: { subnetType: ec2.SubnetType.PUBLIC },
    });

    const targetGroupProps = (name: string): elbv2.ApplicationTargetGroupProps => ({
      targetGroupName: `${project}-${name}`,
      vpc,
      port: containerPort,
      protocol: elbv2.ApplicationProtocol.HTTP,
      targetType: elbv2.TargetType.IP, // Fargate（awsvpc）は IP で登録する
      healthCheck: {
        path: '/health',
        healthyHttpCodes: '200',
        interval: Duration.seconds(10),
        timeout: Duration.seconds(5),
        healthyThresholdCount: 2,
        unhealthyThresholdCount: 2,
      },
      deregistrationDelay: Duration.seconds(10), // 学習用: 切り離しを速くする（既定は 300 秒）
    });
    const blueTg = new elbv2.ApplicationTargetGroup(this, 'BlueTg', targetGroupProps('blue'));
    const greenTg = new elbv2.ApplicationTargetGroup(this, 'GreenTg', targetGroupProps('green'));

    // ECS がルールの「重み」を書き換えてトラフィックを切り替える。最初はブルーが 100%
    const weighted = () =>
      elbv2.ListenerAction.weightedForward([
        { targetGroup: blueTg, weight: 100 },
        { targetGroup: greenTg, weight: 0 },
      ]);
    const notFound = elbv2.ListenerAction.fixedResponse(404, { contentType: 'text/plain', messageBody: 'not found' });

    const prodListener = alb.addListener('ProdListener', {
      port: 80,
      protocol: elbv2.ApplicationProtocol.HTTP,
      open: false, // セキュリティグループは ② で自分で開けている
      defaultAction: notFound,
    });
    const prodRule = new elbv2.ApplicationListenerRule(this, 'ProdRule', {
      listener: prodListener,
      priority: 1,
      conditions: [elbv2.ListenerCondition.pathPatterns(['/*'])],
      action: weighted(),
    });

    const testListener = alb.addListener('TestListener', {
      port: 8080,
      protocol: elbv2.ApplicationProtocol.HTTP,
      open: false,
      defaultAction: notFound,
    });
    const testRule = new elbv2.ApplicationListenerRule(this, 'TestRule', {
      listener: testListener,
      priority: 1,
      conditions: [elbv2.ListenerCondition.pathPatterns(['/*'])],
      action: weighted(),
    });

    // ------------------------------------------------------------
    // ⑨ ECS クラスターとタスク定義（シークレットの注入・awslogs）
    // ------------------------------------------------------------
    const cluster = new ecs.Cluster(this, 'Cluster', {
      clusterName: `${project}-cluster`,
      vpc,
      // Container Insights は費用がかかるので既定は無効（07 章で -c containerInsights=true）
      containerInsightsV2: props.containerInsights ? ecs.ContainerInsights.ENABLED : ecs.ContainerInsights.DISABLED,
    });

    const taskDef = new ecs.FargateTaskDefinition(this, 'TaskDef', {
      family: `${project}-app`,
      cpu: 256, // 0.25 vCPU
      memoryLimitMiB: 512,
      runtimePlatform: {
        cpuArchitecture: ecs.CpuArchitecture.ARM64, // Graviton（CodeBuild も arm64 でビルドする）
        operatingSystemFamily: ecs.OperatingSystemFamily.LINUX,
      },
    });

    const appLogs = new logs.LogGroup(this, 'AppLogs', {
      logGroupName: `/ecs/${project}-app`,
      retention: logs.RetentionDays.ONE_WEEK,
      removalPolicy: RemovalPolicy.DESTROY,
    });

    taskDef.addContainer('App', {
      containerName,
      // 初回は ⑦ で作ったイメージ。2 回目からは、パイプラインが新しいタグに差し替える
      image: ecs.ContainerImage.fromEcrRepository(imageRepo, firstImage.imageTag),
      portMappings: [{ containerPort, name: 'http' }],
      environment: {
        DB_HOST: db.clusterEndpoint.hostname,
        DB_PORT: '5432',
        DB_NAME: 'mogiten',
        CACHE_HOST: cache.attrEndpointAddress,
        CACHE_PORT: cache.attrEndpointPort,
        BOARD_CACHE_SECONDS: '5',
      },
      // ★ パスワードは環境変数に「値」を書かず、Secrets Manager から起動時に注入する
      secrets: {
        DB_USER: ecs.Secret.fromSecretsManager(dbSecret, 'username'),
        DB_PASSWORD: ecs.Secret.fromSecretsManager(dbSecret, 'password'),
      },
      logging: ecs.LogDrivers.awsLogs({ logGroup: appLogs, streamPrefix: 'app' }),
    });

    // ------------------------------------------------------------
    // ⑩ ECS サービス: ネイティブのブルー/グリーン・ベイク時間・アラームでの自動ロールバック・フック
    // ------------------------------------------------------------
    // デプロイ中に見張るアラーム: ALB の後ろのタスクが返した 5xx エラーが 1 分間に 5 回以上
    const target5xxAlarm = new cloudwatch.Alarm(this, 'Target5xxAlarm', {
      alarmName: `${project}-target-5xx`,
      alarmDescription: 'Targets behind the ALB returned 5xx errors (watched during blue/green deployments)',
      metric: alb.metrics.httpCodeTarget(elbv2.HttpCodeTarget.TARGET_5XX_COUNT, {
        period: Duration.minutes(1),
        statistic: 'Sum',
      }),
      threshold: 5,
      comparisonOperator: cloudwatch.ComparisonOperator.GREATER_THAN_OR_EQUAL_TO_THRESHOLD,
      evaluationPeriods: 1,
      datapointsToAlarm: 1,
      treatMissingData: cloudwatch.TreatMissingData.NOT_BREACHING,
    });

    // テスト用のリスナーで新しい版（グリーン）を確かめるフック（lambda/test_traffic_hook）
    const hookLogs = new logs.LogGroup(this, 'HookLogs', {
      logGroupName: `/aws/lambda/${project}-test-traffic-hook`,
      retention: logs.RetentionDays.ONE_WEEK,
      removalPolicy: RemovalPolicy.DESTROY,
    });
    const hookFn = new lambda.Function(this, 'TestTrafficHookFn', {
      functionName: `${project}-test-traffic-hook`,
      runtime: lambda.Runtime.PYTHON_3_12,
      architecture: lambda.Architecture.ARM_64,
      handler: 'app.handler',
      code: lambda.Code.fromAsset(path.join(lambdaDir, 'test_traffic_hook')),
      timeout: Duration.seconds(30),
      environment: {
        TEST_URL: `http://${alb.loadBalancerDnsName}:8080`,
        WAIT_SECONDS: String(props.testWindowSeconds),
      },
      logGroup: hookLogs,
    });

    const service = new ecs.FargateService(this, 'Service', {
      serviceName: `${project}-service`,
      cluster,
      taskDefinition: taskDef,
      desiredCount: props.desiredCount,
      // NAT ゲートウェイを使わず、パブリックサブネット + パブリック IP で ECR・Logs・Secrets Manager に出る
      assignPublicIp: true,
      vpcSubnets: { subnetType: ec2.SubnetType.PUBLIC },
      securityGroups: [appSg],
      minHealthyPercent: 100,
      maxHealthyPercent: 200,
      healthCheckGracePeriod: Duration.seconds(60),
      // ★ ECS ネイティブのブルー/グリーンデプロイ
      deploymentStrategy: ecs.DeploymentStrategy.BLUE_GREEN,
      bakeTime: Duration.minutes(props.bakeTimeMinutes), // 切り替えたあと、ブルーを残して様子を見る時間
      // タスクが起動しない・ヘルスチェックに落ち続けるときは、自動でロールバック
      circuitBreaker: { enable: true, rollback: true },
      // デプロイ中（ベイク時間を含む）にアラームが鳴ったら、自動でロールバック
      deploymentAlarms: {
        alarmNames: [target5xxAlarm.alarmName],
        behavior: ecs.AlarmBehavior.ROLLBACK_ON_ALARM,
      },
      lifecycleHooks: [
        new ecs.DeploymentLifecycleLambdaTarget(hookFn, 'TestTrafficHook', {
          lifecycleStages: [ecs.DeploymentLifecycleStage.POST_TEST_TRAFFIC_SHIFT],
        }),
      ],
      enableECSManagedTags: true,
      propagateTags: ecs.PropagatedTagSource.SERVICE,
    });

    // ブルーのターゲットグループにつなぎ、グリーン・本番とテストのルールを ECS に教える
    const lbTarget = service.loadBalancerTarget({
      containerName,
      containerPort,
      alternateTarget: new ecs.AlternateTarget('GreenTarget', {
        alternateTargetGroup: greenTg,
        productionListener: ecs.ListenerRuleConfiguration.applicationListenerRule(prodRule),
        testListener: ecs.ListenerRuleConfiguration.applicationListenerRule(testRule),
      }),
    });
    lbTarget.attachToApplicationTargetGroup(blueTg);

    // DB とキャッシュができてから、サービスを作る
    service.node.addDependency(db);
    service.node.addDependency(cache);

    // ------------------------------------------------------------
    // ⑪ オートスケーリング: CPU 使用率のターゲット追跡
    // ------------------------------------------------------------
    const scaling = service.autoScaleTaskCount({
      minCapacity: props.desiredCount,
      maxCapacity: props.maxCount,
    });
    scaling.scaleOnCpuUtilization('CpuScaling', {
      targetUtilizationPercent: props.cpuTargetPercent,
      scaleOutCooldown: Duration.seconds(60),
      scaleInCooldown: Duration.seconds(120),
    });

    // ------------------------------------------------------------
    // ⑫ CodePipeline: ソース（CodeCommit）→ ビルド（CodeBuild）→ デプロイ（ECS のブルー/グリーン）
    // ------------------------------------------------------------
    const artifactBucket = new s3.Bucket(this, 'ArtifactBucket', {
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      encryption: s3.BucketEncryption.S3_MANAGED,
      enforceSSL: true,
      lifecycleRules: [{ expiration: Duration.days(14) }],
      removalPolicy: RemovalPolicy.DESTROY,
      autoDeleteObjects: true, // 学習用: cdk destroy で中身ごと消す
    });

    const sourceOutput = new codepipeline.Artifact('Source');
    const buildOutput = new codepipeline.Artifact('Build');

    const pipeline = new codepipeline.Pipeline(this, 'Pipeline', {
      pipelineName: `${project}-pipeline`,
      pipelineType: codepipeline.PipelineType.V2,
      executionMode: codepipeline.ExecutionMode.QUEUED, // 続けて push したら、順番に 1 つずつ
      artifactBucket,
      restartExecutionOnUpdate: false,
      stages: [
        {
          stageName: 'Source',
          actions: [
            new cpactions.CodeCommitSourceAction({
              actionName: 'Source',
              repository: sourceRepo,
              branch: props.branch,
              output: sourceOutput,
              trigger: cpactions.CodeCommitTrigger.EVENTS, // push を EventBridge で受けて始める
            }),
          ],
        },
        {
          stageName: 'Build',
          actions: [
            new cpactions.CodeBuildAction({
              actionName: 'TestAndBuild',
              project: buildProject,
              input: sourceOutput,
              outputs: [buildOutput],
            }),
          ],
        },
        {
          stageName: 'Deploy',
          actions: [
            new cpactions.EcsDeployAction({
              actionName: 'BlueGreenDeploy',
              service,
              imageFile: buildOutput.atPath('imagedefinitions.json'),
              deploymentTimeout: Duration.minutes(60),
            }),
          ],
        },
      ],
    });

    // ------------------------------------------------------------
    // ⑬ 出力（次の章で使う値）
    // ------------------------------------------------------------
    new CfnOutput(this, 'AppUrl', { value: `http://${alb.loadBalancerDnsName}` });
    new CfnOutput(this, 'TestUrl', { value: `http://${alb.loadBalancerDnsName}:8080` });
    new CfnOutput(this, 'GitCloneUrl', { value: `codecommit::${this.region}://${sourceRepo.repositoryName}` });
    new CfnOutput(this, 'ImageRepositoryUri', { value: imageRepo.repositoryUri });
    new CfnOutput(this, 'FirstImageUri', { value: firstImage.imageUri });
    new CfnOutput(this, 'PipelineName', { value: pipeline.pipelineName });
    new CfnOutput(this, 'BuildProjectName', { value: buildProject.projectName });
    new CfnOutput(this, 'ClusterName', { value: cluster.clusterName });
    new CfnOutput(this, 'ServiceName', { value: service.serviceName });
    new CfnOutput(this, 'AlarmName', { value: target5xxAlarm.alarmName });
    new CfnOutput(this, 'DbClusterArn', { value: db.clusterArn });
    new CfnOutput(this, 'DbSecretArn', { value: dbSecret.secretArn });
    new CfnOutput(this, 'CacheEndpoint', { value: cache.attrEndpointAddress });
    new CfnOutput(this, 'AppLogGroup', { value: appLogs.logGroupName });
  }
}
