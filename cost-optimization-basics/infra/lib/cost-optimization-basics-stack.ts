import * as path from 'path';
import { CfnOutput, Duration, RemovalPolicy, Stack, StackProps, Tags, TimeZone } from 'aws-cdk-lib';
import { Construct } from 'constructs';
import * as budgets from 'aws-cdk-lib/aws-budgets';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as s3 from 'aws-cdk-lib/aws-s3';
import * as scheduler from 'aws-cdk-lib/aws-scheduler';
import * as targets from 'aws-cdk-lib/aws-scheduler-targets';

export interface CostOptimizationBasicsStackProps extends StackProps {
  /** サブネットを置く AZ（例: ap-northeast-1a） */
  readonly availabilityZone: string;
  /** 予算の通知先のメールアドレス。空なら、予算を作らない */
  readonly notifyEmail: string;
  /** 1 か月の予算（USD） */
  readonly monthlyBudgetUsd: number;
  /** true なら、停止スケジュールを試すための EC2 インスタンスを 1 台作る（時間課金） */
  readonly createDemoInstance: boolean;
  /** 毎日止める時刻（日本時間の「時」） */
  readonly stopHour: number;
  /** 平日に動かす時刻（日本時間の「時」） */
  readonly startHour: number;
}

export class CostOptimizationBasicsStack extends Stack {
  constructor(scope: Construct, id: string, props: CostOptimizationBasicsStackProps) {
    super(scope, id, props);

    // ------------------------------------------------------------
    // ① 共通のタグ：コスト配分タグとして使う（スタックの全リソースに付く）
    // ------------------------------------------------------------
    const project = 'cost-optimization-basics';
    Tags.of(this).add('Project', project);
    Tags.of(this).add('Environment', 'dev');
    Tags.of(this).add('System', 'tracking');

    // ------------------------------------------------------------
    // ② 停止・開始をする Lambda 関数（ロググループは保持期間つき）
    // ------------------------------------------------------------
    const autoStopValue = 'cdk'; // コンソール編（AutoStop=true）のインスタンスには触らないように分ける
    const functionName = `${project}-ec2-scheduler`;
    const logGroup = new logs.LogGroup(this, 'SchedulerFnLogs', {
      logGroupName: `/aws/lambda/${functionName}`,
      retention: logs.RetentionDays.ONE_WEEK, // 期限のないログを作らない
      removalPolicy: RemovalPolicy.DESTROY,
    });
    const fn = new lambda.Function(this, 'SchedulerFn', {
      functionName,
      runtime: lambda.Runtime.PYTHON_3_12,
      architecture: lambda.Architecture.ARM_64, // Lambda も Graviton のほうが単価が安い
      handler: 'app.handler',
      code: lambda.Code.fromAsset(path.join(__dirname, '..', '..', 'lambda', 'ec2_scheduler'), {
        exclude: ['policy.json', '__pycache__'],
      }),
      timeout: Duration.seconds(30),
      memorySize: 128,
      environment: { TAG_KEY: 'AutoStop', TAG_VALUE: autoStopValue },
      logGroup,
    });

    // ------------------------------------------------------------
    // ③ 権限：止める・動かすのは、AutoStop タグの付いたインスタンスだけ
    // ------------------------------------------------------------
    fn.addToRolePolicy(new iam.PolicyStatement({
      actions: ['ec2:DescribeInstances'], // Describe はリソースを絞れない
      resources: ['*'],
    }));
    fn.addToRolePolicy(new iam.PolicyStatement({
      actions: ['ec2:StopInstances', 'ec2:StartInstances'],
      resources: [this.formatArn({ service: 'ec2', resource: 'instance', resourceName: '*' })],
      conditions: { StringEquals: { 'aws:ResourceTag/AutoStop': autoStopValue } },
    }));

    // ------------------------------------------------------------
    // ④ EventBridge Scheduler：毎日の夜に停止、平日の朝に開始（日本時間）
    // ------------------------------------------------------------
    const jobs = [
      { action: 'stop', hour: props.stopHour, weekDay: '*' }, // 休日に手で動かしても、夜には止まる
      { action: 'start', hour: props.startHour, weekDay: 'MON-FRI' },
    ];
    for (const job of jobs) {
      new scheduler.Schedule(this, `Schedule-${job.action}`, {
        scheduleName: `${project}-${job.action}`,
        schedule: scheduler.ScheduleExpression.cron({
          minute: '0',
          hour: String(job.hour),
          weekDay: job.weekDay,
          timeZone: TimeZone.ASIA_TOKYO,
        }),
        target: new targets.LambdaInvoke(fn, {
          input: scheduler.ScheduleTargetInput.fromObject({ action: job.action }),
          retryAttempts: 2,
          maxEventAge: Duration.minutes(15), // 古くなった停止・開始の指示は捨てる
        }),
      });
    }

    // ------------------------------------------------------------
    // ⑤ VPC：NAT ゲートウェイなし ＋ S3 ゲートウェイエンドポイント（追加料金なし）
    // ------------------------------------------------------------
    const vpc = new ec2.Vpc(this, 'Vpc', {
      vpcName: `${project}-vpc`,
      ipAddresses: ec2.IpAddresses.cidr('10.0.0.0/16'),
      availabilityZones: [props.availabilityZone], // 学習用に AZ は 1 つ
      natGateways: 0,
      subnetConfiguration: [{ name: 'private', subnetType: ec2.SubnetType.PRIVATE_ISOLATED, cidrMask: 24 }],
      gatewayEndpoints: { S3: { service: ec2.GatewayVpcEndpointAwsService.S3 } },
      restrictDefaultSecurityGroup: false,
    });

    // ------------------------------------------------------------
    // ⑥ 試すための EC2：Graviton（t4g.micro）＋ gp3 ＋ AutoStop タグ。パブリック IPv4 は付けない
    // ------------------------------------------------------------
    if (props.createDemoInstance) {
      const sg = new ec2.SecurityGroup(this, 'DemoSg', {
        vpc,
        securityGroupName: `${project}-demo-sg`,
        description: 'No inbound rules',
      });
      const instance = new ec2.Instance(this, 'DemoInstance', {
        instanceName: `${project}-dev`,
        vpc,
        vpcSubnets: { subnetType: ec2.SubnetType.PRIVATE_ISOLATED },
        instanceType: new ec2.InstanceType('t4g.micro'),
        machineImage: ec2.MachineImage.latestAmazonLinux2023({ cpuType: ec2.AmazonLinuxCpuType.ARM_64 }),
        securityGroup: sg,
        requireImdsv2: true,
        blockDevices: [{
          deviceName: '/dev/xvda',
          volume: ec2.BlockDeviceVolume.ebs(8, {
            volumeType: ec2.EbsDeviceVolumeType.GP3,
            encrypted: true,
            deleteOnTermination: true, // 終了したら EBS も消す（未アタッチの EBS を残さない）
          }),
        }],
      });
      Tags.of(instance).add('AutoStop', autoStopValue);
      new CfnOutput(this, 'DemoInstanceId', { value: instance.instanceId });
    }

    // ------------------------------------------------------------
    // ⑦ S3：古い伝票の画像を、安いストレージクラスに自動で移す
    // ------------------------------------------------------------
    const bucket = new s3.Bucket(this, 'SlipBucket', {
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      encryption: s3.BucketEncryption.S3_MANAGED,
      enforceSSL: true,
      lifecycleRules: [
        {
          id: 'slips-to-cheaper-class',
          prefix: 'slips/',
          transitions: [
            { storageClass: s3.StorageClass.INFREQUENT_ACCESS, transitionAfter: Duration.days(30) },
            { storageClass: s3.StorageClass.GLACIER_INSTANT_RETRIEVAL, transitionAfter: Duration.days(90) },
          ],
          expiration: Duration.days(365 * 7), // 架空の保管ルール：7 年で削除
        },
        { id: 'abort-incomplete-uploads', abortIncompleteMultipartUploadAfter: Duration.days(7) },
      ],
      removalPolicy: RemovalPolicy.DESTROY,
      autoDeleteObjects: false, // 中は空のまま使う（消す仕組みの Lambda を増やさない）
    });

    // ------------------------------------------------------------
    // ⑧ 予算：実績 80%・予測 100% でメール（notifyEmail を指定したときだけ）
    // ------------------------------------------------------------
    if (props.notifyEmail) {
      const subscribers = [{ subscriptionType: 'EMAIL', address: props.notifyEmail }];
      new budgets.CfnBudget(this, 'MonthlyBudget', {
        budget: {
          budgetName: `${project}-monthly`,
          budgetType: 'COST',
          timeUnit: 'MONTHLY',
          budgetLimit: { amount: props.monthlyBudgetUsd, unit: 'USD' },
        },
        notificationsWithSubscribers: [
          {
            notification: { notificationType: 'ACTUAL', comparisonOperator: 'GREATER_THAN', threshold: 80, thresholdType: 'PERCENTAGE' },
            subscribers,
          },
          {
            notification: { notificationType: 'FORECASTED', comparisonOperator: 'GREATER_THAN', threshold: 100, thresholdType: 'PERCENTAGE' },
            subscribers,
          },
        ],
      });
    }

    // ------------------------------------------------------------
    // ⑨ 出力：動作確認に使う名前
    // ------------------------------------------------------------
    new CfnOutput(this, 'SchedulerFunctionName', { value: fn.functionName });
    new CfnOutput(this, 'SlipBucketName', { value: bucket.bucketName });
  }
}
