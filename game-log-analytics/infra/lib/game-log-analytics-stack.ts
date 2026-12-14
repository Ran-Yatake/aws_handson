import * as fs from 'fs';
import * as path from 'path';
import { Annotations, CfnOutput, Duration, RemovalPolicy, Size, Stack, StackProps, TimeZone } from 'aws-cdk-lib';
import { Construct } from 'constructs';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import * as firehose from 'aws-cdk-lib/aws-kinesisfirehose';
import * as glue from 'aws-cdk-lib/aws-glue';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as kinesis from 'aws-cdk-lib/aws-kinesis';
import * as kda from 'aws-cdk-lib/aws-kinesisanalyticsv2';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import * as lambdaEventSources from 'aws-cdk-lib/aws-lambda-event-sources';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as redshiftserverless from 'aws-cdk-lib/aws-redshiftserverless';
import * as s3 from 'aws-cdk-lib/aws-s3';
import * as s3assets from 'aws-cdk-lib/aws-s3-assets';

/** Flink アプリに同梱する Kinesis コネクタの JAR（tools/fetch_flink_connector.py でダウンロードする） */
export const FLINK_CONNECTOR_JAR = 'flink-sql-connector-aws-kinesis-streams-5.0.0-1.20.jar';

export interface GameLogAnalyticsStackProps extends StackProps {
  readonly availabilityZones: string[];
  readonly redshiftBaseCapacity: number;
  readonly redshiftMaxCapacity: number;
}

export class GameLogAnalyticsStack extends Stack {
  constructor(scope: Construct, id: string, props: GameLogAnalyticsStackProps) {
    super(scope, id, props);

    const project = 'game-log';

    // ------------------------------------------------------------
    // ① S3 バケット: 生ログを貯める「データレイク」
    // ------------------------------------------------------------
    const lakeBucket = new s3.Bucket(this, 'LakeBucket', {
      bucketName: `${project}-lake-${this.account}`,
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      encryption: s3.BucketEncryption.S3_MANAGED,
      enforceSSL: true,
      removalPolicy: RemovalPolicy.DESTROY,
      autoDeleteObjects: true, // cdk destroy で中身ごと削除する（学習用）
    });

    // ------------------------------------------------------------
    // ② Kinesis Data Streams: 入力（プレイログ）と出力（集計結果）
    // ------------------------------------------------------------
    const eventStream = new kinesis.Stream(this, 'EventStream', {
      streamName: `${project}-events`,
      streamMode: kinesis.StreamMode.PROVISIONED,
      shardCount: 1,
      retentionPeriod: Duration.hours(24),
    });
    eventStream.applyRemovalPolicy(RemovalPolicy.DESTROY);

    const hotAreaStream = new kinesis.Stream(this, 'HotAreaStream', {
      streamName: `${project}-hot-areas`,
      streamMode: kinesis.StreamMode.PROVISIONED,
      shardCount: 1,
      retentionPeriod: Duration.hours(24),
    });
    hotAreaStream.applyRemovalPolicy(RemovalPolicy.DESTROY);

    // ------------------------------------------------------------
    // ③ Amazon Data Firehose: 生ログを日付ごとのフォルダに分けて S3 へ
    // ------------------------------------------------------------
    const firehoseLogGroup = new logs.LogGroup(this, 'FirehoseLogs', {
      logGroupName: `/aws/kinesisfirehose/${project}-to-s3`,
      retention: logs.RetentionDays.ONE_WEEK,
      removalPolicy: RemovalPolicy.DESTROY,
    });
    new firehose.DeliveryStream(this, 'ToS3', {
      deliveryStreamName: `${project}-to-s3`,
      source: new firehose.KinesisStreamSource(eventStream),
      destination: new firehose.S3Bucket(lakeBucket, {
        // Hive 形式のパーティション（dt=2026-12-08）。Spectrum の外部テーブルからそのまま使える
        dataOutputPrefix: 'raw/dt=!{timestamp:yyyy-MM-dd}/',
        errorOutputPrefix: 'errors/!{firehose:error-output-type}/dt=!{timestamp:yyyy-MM-dd}/',
        timeZone: TimeZone.ASIA_TOKYO, // フォルダの日付を日本時間にする
        bufferingInterval: Duration.seconds(60), // 学習用に短め（結果をすぐ見たい）
        bufferingSize: Size.mebibytes(5),
        compression: firehose.Compression.UNCOMPRESSED, // 中身を目で確認できるように圧縮しない
        fileExtension: '.json',
        loggingConfig: new firehose.EnableLogging(firehoseLogGroup),
      }),
    });

    // ------------------------------------------------------------
    // ④ Amazon Managed Service for Apache Flink: 死亡多発エリアのウィンドウ集計
    // ------------------------------------------------------------
    const flinkDir = path.join(__dirname, '..', '..', 'flink');
    if (!fs.existsSync(path.join(flinkDir, 'lib', FLINK_CONNECTOR_JAR))) {
      Annotations.of(this).addWarning(
        `flink/lib/${FLINK_CONNECTOR_JAR} がありません。02 章の手順で tools/fetch_flink_connector.py を実行してください（ないと Flink アプリが起動しません）。`,
      );
    }
    // flink/ フォルダ（main.py と lib/*.jar）が zip になって S3 にアップロードされる
    const flinkCode = new s3assets.Asset(this, 'FlinkCode', {
      path: flinkDir,
      exclude: ['__pycache__', '*.pyc', '*.part', '.gitkeep'],
    });

    const flinkLogGroup = new logs.LogGroup(this, 'FlinkLogs', {
      logGroupName: `/aws/kinesis-analytics/${project}-flink`,
      retention: logs.RetentionDays.ONE_WEEK,
      removalPolicy: RemovalPolicy.DESTROY,
    });
    const flinkLogStream = new logs.LogStream(this, 'FlinkLogStream', {
      logGroup: flinkLogGroup,
      logStreamName: 'application',
      removalPolicy: RemovalPolicy.DESTROY,
    });

    const flinkRole = new iam.Role(this, 'FlinkRole', {
      roleName: `${project}-flink-role`,
      assumedBy: new iam.ServicePrincipal('kinesisanalytics.amazonaws.com'),
    });
    flinkCode.grantRead(flinkRole);
    eventStream.grantRead(flinkRole);
    hotAreaStream.grantWrite(flinkRole);
    flinkRole.addToPolicy(
      new iam.PolicyStatement({
        actions: ['logs:DescribeLogGroups', 'logs:DescribeLogStreams', 'logs:PutLogEvents'],
        resources: [flinkLogGroup.logGroupArn, `${flinkLogGroup.logGroupArn}:log-stream:*`],
      }),
    );

    const flinkApp = new kda.CfnApplication(this, 'FlinkApp', {
      applicationName: `${project}-flink`,
      applicationDescription: '直近 1 分の死亡多発エリアを集計する PyFlink アプリ',
      runtimeEnvironment: 'FLINK-1_20',
      serviceExecutionRole: flinkRole.roleArn,
      applicationConfiguration: {
        applicationCodeConfiguration: {
          codeContentType: 'ZIPFILE',
          codeContent: {
            s3ContentLocation: { bucketArn: flinkCode.bucket.bucketArn, fileKey: flinkCode.s3ObjectKey },
          },
        },
        environmentProperties: {
          propertyGroups: [
            {
              // PyFlink アプリの起動方法（どの Python ファイルを動かし、どの JAR を読み込むか）
              propertyGroupId: 'kinesis.analytics.flink.run.options',
              propertyMap: { python: 'main.py', jarfile: `lib/${FLINK_CONNECTOR_JAR}` },
            },
            {
              propertyGroupId: 'InputStream0',
              propertyMap: {
                'stream.arn': eventStream.streamArn,
                'aws.region': this.region,
                'flink.source.init.position': 'LATEST', // 起動した時点から後のデータを読む
              },
            },
            {
              propertyGroupId: 'OutputStream0',
              propertyMap: { 'stream.arn': hotAreaStream.streamArn, 'aws.region': this.region },
            },
          ],
        },
        flinkApplicationConfiguration: {
          // 学習用に最小構成（並列度 1 = 1 KPU、自動スケーリングなし）
          parallelismConfiguration: {
            configurationType: 'CUSTOM',
            parallelism: 1,
            parallelismPerKpu: 1,
            autoScalingEnabled: false,
          },
          checkpointConfiguration: { configurationType: 'DEFAULT' },
          monitoringConfiguration: { configurationType: 'CUSTOM', logLevel: 'INFO', metricsLevel: 'APPLICATION' },
        },
        applicationSnapshotConfiguration: { snapshotsEnabled: false },
      },
    });
    flinkApp.node.addDependency(flinkRole);

    const flinkLogging = new kda.CfnApplicationCloudWatchLoggingOption(this, 'FlinkAppLogging', {
      applicationName: flinkApp.ref,
      cloudWatchLoggingOption: {
        logStreamArn: `arn:${this.partition}:logs:${this.region}:${this.account}:log-group:${flinkLogGroup.logGroupName}:log-stream:${flinkLogStream.logStreamName}`,
      },
    });
    flinkLogging.addResourceDependency(flinkApp);

    // ------------------------------------------------------------
    // ⑤ Lambda + DynamoDB: 集計結果を受け取って保存する
    // ------------------------------------------------------------
    const hotAreaTable = new dynamodb.TableV2(this, 'HotAreaTable', {
      tableName: `${project}-hot-areas`,
      partitionKey: { name: 'window_type', type: dynamodb.AttributeType.STRING },
      sortKey: { name: 'window_key', type: dynamodb.AttributeType.STRING },
      billing: dynamodb.Billing.onDemand(),
      timeToLiveAttribute: 'expires_at', // 古い集計結果は自動で消える
      removalPolicy: RemovalPolicy.DESTROY,
    });

    const writer = new lambda.Function(this, 'HotAreaWriter', {
      functionName: `${project}-hot-area-writer`,
      runtime: lambda.Runtime.PYTHON_3_12,
      handler: 'writer.handler',
      code: lambda.Code.fromAsset(path.join(__dirname, '..', '..', 'lambda', 'hot_areas')),
      timeout: Duration.seconds(30),
      memorySize: 256,
      environment: { TABLE_NAME: hotAreaTable.tableName, TTL_HOURS: '6' },
      logGroup: new logs.LogGroup(this, 'HotAreaWriterLogs', {
        logGroupName: `/aws/lambda/${project}-hot-area-writer`,
        retention: logs.RetentionDays.ONE_WEEK,
        removalPolicy: RemovalPolicy.DESTROY,
      }),
    });
    hotAreaTable.grantWriteData(writer);
    writer.addEventSource(
      new lambdaEventSources.KinesisEventSource(hotAreaStream, {
        startingPosition: lambda.StartingPosition.LATEST,
        batchSize: 100,
        maxBatchingWindow: Duration.seconds(5),
        retryAttempts: 2,
      }),
    );

    // ------------------------------------------------------------
    // ⑥ Glue データカタログ: S3 の生ログを「外部テーブル」として定義（Redshift Spectrum 用）
    // ------------------------------------------------------------
    const glueDbName = 'game_log_raw';
    const glueDb = new glue.CfnDatabase(this, 'GlueDatabase', {
      catalogId: this.account,
      databaseInput: { name: glueDbName, description: 'ゲームのプレイログ（S3 の生データ）' },
    });
    const rawTable = new glue.CfnTable(this, 'RawEventsTable', {
      catalogId: this.account,
      databaseName: glueDbName,
      tableInput: {
        name: 'raw_events',
        tableType: 'EXTERNAL_TABLE',
        parameters: { classification: 'json', EXTERNAL: 'TRUE' },
        partitionKeys: [{ name: 'dt', type: 'string' }],
        storageDescriptor: {
          location: `s3://${lakeBucket.bucketName}/raw/`,
          inputFormat: 'org.apache.hadoop.mapred.TextInputFormat',
          outputFormat: 'org.apache.hadoop.hive.ql.io.HiveIgnoreKeyTextOutputFormat',
          serdeInfo: {
            serializationLibrary: 'org.openx.data.jsonserde.JsonSerDe',
            parameters: { 'ignore.malformed.json': 'true' },
          },
          columns: [
            { name: 'event_id', type: 'string' },
            { name: 'event_type', type: 'string' },
            { name: 'ts', type: 'bigint' },
            { name: 'event_time', type: 'string' },
            { name: 'player_id', type: 'string' },
            { name: 'session_id', type: 'string' },
            { name: 'platform', type: 'string' },
            { name: 'area_id', type: 'string' },
            { name: 'x', type: 'double' },
            { name: 'y', type: 'double' },
            { name: 'level', type: 'int' },
            { name: 'target', type: 'string' },
            { name: 'item', type: 'string' },
            { name: 'amount', type: 'int' },
          ],
        },
      },
    });
    rawTable.addResourceDependency(glueDb);

    // ------------------------------------------------------------
    // ⑦ Redshift Serverless: VPC・IAM ロール・名前空間・ワークグループ
    // ------------------------------------------------------------
    // インターネットに出ない「隔離された」サブネットだけの VPC（NAT ゲートウェイなし = 時間課金なし）
    const vpc = new ec2.Vpc(this, 'Vpc', {
      vpcName: `${project}-vpc`,
      ipAddresses: ec2.IpAddresses.cidr('10.40.0.0/16'),
      availabilityZones: props.availabilityZones, // Redshift Serverless は 3 つの AZ のサブネットが必要
      natGateways: 0,
      subnetConfiguration: [{ name: 'redshift', subnetType: ec2.SubnetType.PRIVATE_ISOLATED, cidrMask: 24 }],
      restrictDefaultSecurityGroup: false,
    });
    const redshiftSg = new ec2.SecurityGroup(this, 'RedshiftSg', {
      vpc,
      securityGroupName: `${project}-redshift-sg`,
      description: 'Redshift Serverless workgroup',
      allowAllOutbound: true,
    });

    // Redshift が COPY / Spectrum で S3 と Glue を読むためのロール
    const redshiftRole = new iam.Role(this, 'RedshiftRole', {
      roleName: `${project}-redshift-role`,
      assumedBy: new iam.CompositePrincipal(
        new iam.ServicePrincipal('redshift.amazonaws.com'),
        new iam.ServicePrincipal('redshift-serverless.amazonaws.com'),
      ),
    });
    lakeBucket.grantRead(redshiftRole);
    redshiftRole.addToPolicy(
      new iam.PolicyStatement({
        actions: [
          'glue:GetDatabase',
          'glue:GetDatabases',
          'glue:GetTable',
          'glue:GetTables',
          'glue:GetPartition',
          'glue:GetPartitions',
          'glue:BatchGetPartition',
          'glue:CreatePartition',
          'glue:BatchCreatePartition',
        ],
        resources: [
          `arn:${this.partition}:glue:${this.region}:${this.account}:catalog`,
          `arn:${this.partition}:glue:${this.region}:${this.account}:database/${glueDbName}`,
          `arn:${this.partition}:glue:${this.region}:${this.account}:table/${glueDbName}/*`,
        ],
      }),
    );

    const namespace = new redshiftserverless.CfnNamespace(this, 'Namespace', {
      namespaceName: `${project}-ns`,
      dbName: 'dev',
      adminUsername: 'admin',
      manageAdminPassword: true, // パスワードは Redshift が自動生成して Secrets Manager に保存する
      iamRoles: [redshiftRole.roleArn],
      defaultIamRoleArn: redshiftRole.roleArn, // SQL で IAM_ROLE default と書けるようにする
    });
    namespace.applyRemovalPolicy(RemovalPolicy.DESTROY);

    const workgroup = new redshiftserverless.CfnWorkgroup(this, 'Workgroup', {
      workgroupName: `${project}-wg`,
      namespaceName: namespace.namespaceName,
      baseCapacity: props.redshiftBaseCapacity, // 学習用に最小（4 RPU）
      maxCapacity: props.redshiftMaxCapacity, // 自動スケールの上限（使いすぎ防止）
      subnetIds: vpc.isolatedSubnets.map((s) => s.subnetId),
      securityGroupIds: [redshiftSg.securityGroupId],
      publiclyAccessible: false,
      enhancedVpcRouting: false,
    });
    workgroup.addResourceDependency(namespace);
    workgroup.applyRemovalPolicy(RemovalPolicy.DESTROY);

    // ------------------------------------------------------------
    // ⑧ Amazon Quick Sight 用の準備（任意・07 章）: VPC 接続用のセキュリティグループとロール
    // ------------------------------------------------------------
    const quickSg = new ec2.SecurityGroup(this, 'QuickSightSg', {
      vpc,
      securityGroupName: `${project}-quicksight-sg`,
      description: 'Amazon Quick Sight VPC connection',
      allowAllOutbound: true,
    });
    redshiftSg.addIngressRule(quickSg, ec2.Port.tcp(5439), 'Quick Sight から Redshift へ');
    quickSg.addIngressRule(redshiftSg, ec2.Port.allTcp(), 'Redshift からの戻りの通信');

    const quickVpcRole = new iam.Role(this, 'QuickSightVpcRole', {
      roleName: `${project}-quicksight-vpc-role`,
      assumedBy: new iam.ServicePrincipal('quicksight.amazonaws.com'),
    });
    quickVpcRole.addToPolicy(
      new iam.PolicyStatement({
        actions: [
          'ec2:CreateNetworkInterface',
          'ec2:ModifyNetworkInterfaceAttribute',
          'ec2:DeleteNetworkInterface',
          'ec2:DescribeSubnets',
          'ec2:DescribeSecurityGroups',
        ],
        resources: ['*'], // ENI の ID は作られるまで決まらないため
      }),
    );

    // ------------------------------------------------------------
    // ⑨ 出力: 次の手順で使う値
    // ------------------------------------------------------------
    new CfnOutput(this, 'EventStreamName', { value: eventStream.streamName });
    new CfnOutput(this, 'HotAreaTableName', { value: hotAreaTable.tableName });
    new CfnOutput(this, 'LakeBucketName', { value: lakeBucket.bucketName });
    new CfnOutput(this, 'FlinkApplicationName', { value: flinkApp.ref });
    new CfnOutput(this, 'RedshiftWorkgroupName', { value: workgroup.workgroupName });
    new CfnOutput(this, 'RedshiftRoleArn', { value: redshiftRole.roleArn });
    new CfnOutput(this, 'QuickSightSubnetIds', { value: vpc.isolatedSubnets.map((s) => s.subnetId).join(',') });
    new CfnOutput(this, 'QuickSightSecurityGroupId', { value: quickSg.securityGroupId });
    new CfnOutput(this, 'QuickSightVpcRoleArn', { value: quickVpcRole.roleArn });
  }
}

