import * as path from 'path';
import { ArnFormat, CfnOutput, Duration, Expiration, RemovalPolicy, Stack, StackProps } from 'aws-cdk-lib';
import { Construct } from 'constructs';
import * as appsync from 'aws-cdk-lib/aws-appsync';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as kinesis from 'aws-cdk-lib/aws-kinesis';
import * as kda from 'aws-cdk-lib/aws-kinesisanalyticsv2';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import * as lambdaEventSources from 'aws-cdk-lib/aws-lambda-event-sources';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as s3assets from 'aws-cdk-lib/aws-s3-assets';

export interface MarketDashboardStackProps extends StackProps {
  /** 急騰・急落とみなす変化率（%） */
  readonly spikeThresholdPct: number;
  /** 移動平均のウィンドウの幅（秒） */
  readonly maWindowSeconds: number;
  /** 移動平均のウィンドウをずらす間隔（秒） */
  readonly maSlideSeconds: number;
}

export class MarketDashboardStack extends Stack {
  constructor(scope: Construct, id: string, props: MarketDashboardStackProps) {
    super(scope, id, props);

    // Lambda ごとにロググループを作る（cdk destroy で一緒に消えるように）
    const logGroup = (name: string) =>
      new logs.LogGroup(this, `${name}Logs`, {
        logGroupName: `/aws/lambda/market-dashboard-${name.toLowerCase()}`,
        retention: logs.RetentionDays.ONE_WEEK,
        removalPolicy: RemovalPolicy.DESTROY,
      });

    // ------------------------------------------------------------
    // ① Kinesis Data Streams: 入力 (ticks) と、Flink の出力 (signals) の 2 本
    // ------------------------------------------------------------
    const ticksStream = new kinesis.Stream(this, 'TicksStream', {
      streamName: 'market-dashboard-ticks',
      streamMode: kinesis.StreamMode.PROVISIONED,
      shardCount: 1,
      retentionPeriod: Duration.hours(24),
    });
    const signalsStream = new kinesis.Stream(this, 'SignalsStream', {
      streamName: 'market-dashboard-signals',
      streamMode: kinesis.StreamMode.PROVISIONED,
      shardCount: 1,
      retentionPeriod: Duration.hours(24),
    });
    ticksStream.applyRemovalPolicy(RemovalPolicy.DESTROY);
    signalsStream.applyRemovalPolicy(RemovalPolicy.DESTROY);

    // ------------------------------------------------------------
    // ② DynamoDB: 銘柄ごとの最新値 (latest) と、アラートの履歴 (alerts)
    // ------------------------------------------------------------
    const latestTable = new dynamodb.TableV2(this, 'LatestTable', {
      tableName: 'market-dashboard-latest',
      partitionKey: { name: 'symbol', type: dynamodb.AttributeType.STRING },
      billing: dynamodb.Billing.onDemand(),
      removalPolicy: RemovalPolicy.DESTROY,
    });
    const alertsTable = new dynamodb.TableV2(this, 'AlertsTable', {
      tableName: 'market-dashboard-alerts',
      partitionKey: { name: 'day', type: dynamodb.AttributeType.STRING }, // 例: 2026-12-08（日本時間）
      sortKey: { name: 'sk', type: dynamodb.AttributeType.STRING }, // 例: 1796700000000#MOCHI
      billing: dynamodb.Billing.onDemand(),
      timeToLiveAttribute: 'expiresAt', // 24 時間たったアラートは自動で削除
      removalPolicy: RemovalPolicy.DESTROY,
    });

    // ------------------------------------------------------------
    // ③ AppSync Events: WebSocket で画面にリアルタイム配信する
    //    発行 (publish) は IAM（Lambda だけ）、購読 (subscribe) は API キー（ブラウザ）
    // ------------------------------------------------------------
    const eventApi = new appsync.EventApi(this, 'EventApi', {
      apiName: 'market-dashboard-events',
      authorizationConfig: {
        authProviders: [
          {
            authorizationType: appsync.AppSyncAuthorizationType.API_KEY,
            apiKeyConfig: {
              name: 'dashboard',
              description: 'ダッシュボード（ブラウザ）の購読用。学習用のため HTML に貼り付けて使う',
              expires: Expiration.after(Duration.days(7)), // デプロイし直すと 7 日後に延長される
            },
          },
          { authorizationType: appsync.AppSyncAuthorizationType.IAM },
        ],
        connectionAuthModeTypes: [appsync.AppSyncAuthorizationType.API_KEY, appsync.AppSyncAuthorizationType.IAM],
        defaultPublishAuthModeTypes: [appsync.AppSyncAuthorizationType.IAM],
        defaultSubscribeAuthModeTypes: [appsync.AppSyncAuthorizationType.API_KEY],
      },
    });
    // チャネル名前空間 market → /market/prices と /market/alerts を使う
    eventApi.addChannelNamespace('MarketNamespace', {
      channelNamespaceName: 'market',
      authorizationConfig: {
        publishAuthModeTypes: [appsync.AppSyncAuthorizationType.IAM],
        subscribeAuthModeTypes: [appsync.AppSyncAuthorizationType.API_KEY],
      },
    });
    const apiKey = eventApi.apiKeys['dashboard'].attrApiKey;

    // ------------------------------------------------------------
    // ④ Flink アプリのコード: flink/ フォルダを zip にして S3 にアップロード
    // ------------------------------------------------------------
    const flinkCode = new s3assets.Asset(this, 'FlinkCode', {
      path: path.join(__dirname, '..', '..', 'flink'),
      exclude: ['__pycache__', '*.pyc', '.gitkeep', '*.part'],
    });

    // ------------------------------------------------------------
    // ⑤ Flink 用の IAM ロール: Managed Service for Apache Flink が引き受ける
    // ------------------------------------------------------------
    const flinkLogGroup = new logs.LogGroup(this, 'FlinkLogs', {
      logGroupName: '/aws/kinesis-analytics/market-dashboard-flink',
      retention: logs.RetentionDays.ONE_WEEK,
      removalPolicy: RemovalPolicy.DESTROY,
    });
    const flinkLogStream = new logs.LogStream(this, 'FlinkLogStream', {
      logGroup: flinkLogGroup,
      logStreamName: 'application',
      removalPolicy: RemovalPolicy.DESTROY,
    });

    const flinkRole = new iam.Role(this, 'FlinkRole', {
      roleName: 'market-dashboard-flink-role',
      assumedBy: new iam.ServicePrincipal('kinesisanalytics.amazonaws.com', {
        conditions: { StringEquals: { 'aws:SourceAccount': this.account } }, // 混乱した代理対策
      }),
    });
    flinkCode.grantRead(flinkRole); // コードの zip を読む
    ticksStream.grantRead(flinkRole); // ticks を読む
    signalsStream.grantWrite(flinkRole); // signals に書く
    flinkRole.addToPolicy(
      new iam.PolicyStatement({
        actions: ['logs:DescribeLogStreams', 'logs:PutLogEvents'],
        resources: [flinkLogGroup.logGroupArn],
      }),
    );
    flinkRole.addToPolicy(
      new iam.PolicyStatement({ actions: ['logs:DescribeLogGroups'], resources: ['*'] }),
    );

    // ------------------------------------------------------------
    // ⑥ Managed Service for Apache Flink のアプリ（L2 が無いので L1 の CfnApplication）
    //    作成直後は「準備完了 (READY)」で止まっている。05 章で自分で起動する
    // ------------------------------------------------------------
    const flinkApp = new kda.CfnApplication(this, 'FlinkApp', {
      applicationName: 'market-dashboard-flink',
      applicationDescription: '移動平均と急騰・急落の検知（PyFlink）',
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
              // PyFlink の起動方法：実行する Python ファイルと、同梱するコネクタの JAR
              propertyGroupId: 'kinesis.analytics.flink.run.options',
              propertyMap: {
                python: 'main.py',
                jarfile: 'lib/flink-sql-connector-aws-kinesis-streams-5.1.0-1.20.jar',
              },
            },
            {
              // main.py が読む設定（05 章）
              propertyGroupId: 'MarketConfig',
              propertyMap: {
                Region: this.region,
                TicksStreamArn: ticksStream.streamArn,
                SignalsStreamArn: signalsStream.streamArn,
                SpikeThresholdPct: String(props.spikeThresholdPct),
                MaWindowSeconds: String(props.maWindowSeconds),
                MaSlideSeconds: String(props.maSlideSeconds),
              },
            },
          ],
        },
        flinkApplicationConfiguration: {
          // 並列度 1・1 KPU。学習用の最小構成で、自動スケーリングもしない
          parallelismConfiguration: {
            configurationType: 'CUSTOM',
            parallelism: 1,
            parallelismPerKpu: 1,
            autoScalingEnabled: false,
          },
          checkpointConfiguration: { configurationType: 'DEFAULT' }, // チェックポイントは既定（有効・1 分ごと）
          monitoringConfiguration: { configurationType: 'CUSTOM', logLevel: 'INFO', metricsLevel: 'APPLICATION' },
        },
        // スナップショットを無効にして、停止・削除をすばやくする（学習用）
        applicationSnapshotConfiguration: { snapshotsEnabled: false },
      },
    });
    flinkApp.node.addDependency(flinkRole); // ロールの権限ができてからアプリを作る

    new kda.CfnApplicationCloudWatchLoggingOption(this, 'FlinkAppLogging', {
      applicationName: flinkApp.ref,
      cloudWatchLoggingOption: {
        logStreamArn: this.formatArn({
          service: 'logs',
          resource: 'log-group',
          resourceName: `${flinkLogGroup.logGroupName}:log-stream:${flinkLogStream.logStreamName}`,
          arnFormat: ArnFormat.COLON_RESOURCE_NAME,
        }),
      },
    });

    // ------------------------------------------------------------
    // ⑦ Lambda (writer): signals → AppSync Events に配信 + DynamoDB に保存
    // ------------------------------------------------------------
    const code = lambda.Code.fromAsset(path.join(__dirname, '..', '..', 'lambda', 'market'), {
      exclude: ['__pycache__'],
    });
    const tableEnv = {
      LATEST_TABLE: latestTable.tableName,
      ALERTS_TABLE: alertsTable.tableName,
    };

    const writer = new lambda.Function(this, 'WriterFunction', {
      functionName: 'market-dashboard-writer',
      runtime: lambda.Runtime.PYTHON_3_12,
      handler: 'writer.handler',
      code,
      timeout: Duration.seconds(30),
      memorySize: 256,
      environment: { ...tableEnv, EVENTS_HTTP_DNS: eventApi.httpDns },
      logGroup: logGroup('Writer'),
    });
    latestTable.grantWriteData(writer);
    alertsTable.grantWriteData(writer);
    eventApi.grantPublish(writer); // IAM で発行できるのはこの Lambda だけ
    writer.addEventSource(
      new lambdaEventSources.KinesisEventSource(signalsStream, {
        startingPosition: lambda.StartingPosition.LATEST, // これから届くデータだけを読む
        batchSize: 100,
        maxBatchingWindow: Duration.seconds(0), // 待たずにすぐ呼ぶ（低遅延優先）
        retryAttempts: 2,
      }),
    );

    // ------------------------------------------------------------
    // ⑧ Lambda (snapshot) + 関数 URL: 画面を開いたときの初期データ
    // ------------------------------------------------------------
    const snapshot = new lambda.Function(this, 'SnapshotFunction', {
      functionName: 'market-dashboard-snapshot',
      runtime: lambda.Runtime.PYTHON_3_12,
      handler: 'snapshot.handler',
      code,
      timeout: Duration.seconds(10),
      environment: tableEnv,
      logGroup: logGroup('Snapshot'),
    });
    latestTable.grantReadData(snapshot);
    alertsTable.grantReadData(snapshot);
    // 注意: 学習用のため認証なし。URL を他人に公開しないこと。
    const snapshotUrl = snapshot.addFunctionUrl({
      authType: lambda.FunctionUrlAuthType.NONE,
      cors: { allowedOrigins: ['*'], allowedMethods: [lambda.HttpMethod.GET] },
    });

    // ------------------------------------------------------------
    // ⑨ 出力: 次の手順で使う値
    // ------------------------------------------------------------
    new CfnOutput(this, 'TicksStreamName', { value: ticksStream.streamName });
    new CfnOutput(this, 'SignalsStreamName', { value: signalsStream.streamName });
    new CfnOutput(this, 'FlinkAppName', { value: flinkApp.ref });
    new CfnOutput(this, 'EventsHttpDns', { value: eventApi.httpDns });
    new CfnOutput(this, 'EventsRealtimeDns', { value: eventApi.realtimeDns });
    new CfnOutput(this, 'SnapshotUrl', { value: snapshotUrl.url });
    // ダッシュボードに貼り付ける設定（学習用：API キーを含むので公開しないこと）
    new CfnOutput(this, 'DashboardConfig', {
      value: Stack.of(this).toJsonString({
        snapshotUrl: snapshotUrl.url,
        httpDns: eventApi.httpDns,
        realtimeDns: eventApi.realtimeDns,
        apiKey,
      }),
    });
  }
}
