import * as path from 'path';
import { CfnOutput, Duration, RemovalPolicy, Stack, StackProps } from 'aws-cdk-lib';
import { Construct } from 'constructs';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as kinesis from 'aws-cdk-lib/aws-kinesis';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import * as lambdaEventSources from 'aws-cdk-lib/aws-lambda-event-sources';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as opensearch from 'aws-cdk-lib/aws-opensearchservice';
import * as scheduler from 'aws-cdk-lib/aws-scheduler';
import * as schedulerTargets from 'aws-cdk-lib/aws-scheduler-targets';
import * as secretsmanager from 'aws-cdk-lib/aws-secretsmanager';
import * as apigwv2 from 'aws-cdk-lib/aws-apigatewayv2';
import { HttpLambdaIntegration } from 'aws-cdk-lib/aws-apigatewayv2-integrations';

/** 収集するデータソースの設定（infra/sources.json） */
export interface SourceConfig {
  readonly type: 'hackernews' | 'rss';
  readonly name: string;
  readonly lang: string;
  readonly limit?: number;
  readonly url?: string;
}

export interface TrendBotStackProps extends StackProps {
  readonly sources: SourceConfig[];
  readonly collectEveryMinutes: number;
}

export class TrendBotStack extends Stack {
  constructor(scope: Construct, id: string, props: TrendBotStackProps) {
    super(scope, id, props);

    const code = lambda.Code.fromAsset(path.join(__dirname, '..', '..', 'lambda', 'trend'));
    const indexName = 'posts';

    // Lambda ごとにロググループを作る（cdk destroy で一緒に消えるように）
    const logGroup = (name: string) =>
      new logs.LogGroup(this, `${name}Logs`, {
        logGroupName: `/aws/lambda/trend-bot-${name.toLowerCase()}`,
        retention: logs.RetentionDays.ONE_WEEK,
        removalPolicy: RemovalPolicy.DESTROY,
      });

    // ------------------------------------------------------------
    // 1. Secrets Manager: OpenSearch の管理者 (admin) のパスワード
    // ------------------------------------------------------------
    const adminSecret = new secretsmanager.Secret(this, 'OpenSearchAdminSecret', {
      secretName: 'trend-bot/opensearch-admin',
      description: 'OpenSearch の管理者ユーザー admin のパスワード',
      generateSecretString: {
        secretStringTemplate: JSON.stringify({ username: 'admin' }),
        generateStringKey: 'password',
        passwordLength: 20,
        requireEachIncludedType: true, // 大文字・小文字・数字・記号をすべて含める（OpenSearch の要件）
        excludeCharacters: '"\'\\/@`:% ',
      },
      removalPolicy: RemovalPolicy.DESTROY,
    });

    // ------------------------------------------------------------
    // 2. Amazon OpenSearch Service: 投稿を保存して、検索・集計する
    // ------------------------------------------------------------
    const domain = new opensearch.Domain(this, 'Domain', {
      domainName: 'trend-bot',
      version: opensearch.EngineVersion.OPENSEARCH_2_19,
      capacity: {
        dataNodes: 1, // 学習用なので 1 台だけ（本番では 3 台以上・複数 AZ）
        dataNodeInstanceType: 't3.small.search',
        multiAzWithStandbyEnabled: false,
      },
      ebs: { volumeSize: 10, volumeType: ec2.EbsDeviceVolumeType.GP3 },
      zoneAwareness: { enabled: false },
      // ユーザー名とパスワード（Basic 認証）でログインできるようにする。
      // HTTPS 必須・通信と保存データの暗号化・きめ細かなアクセス制御も自動で有効になる
      useUnsignedBasicAuth: true,
      fineGrainedAccessControl: {
        masterUserName: 'admin',
        masterUserPassword: adminSecret.secretValueFromJson('password'),
      },
      removalPolicy: RemovalPolicy.DESTROY,
    });

    // ------------------------------------------------------------
    // 3. Kinesis Data Streams: 収集と分析の間のバッファ
    // ------------------------------------------------------------
    const stream = new kinesis.Stream(this, 'Stream', {
      streamName: 'trend-bot-stream',
      streamMode: kinesis.StreamMode.PROVISIONED,
      shardCount: 1,
      retentionPeriod: Duration.hours(24),
    });
    stream.applyRemovalPolicy(RemovalPolicy.DESTROY);

    // ------------------------------------------------------------
    // 4. Lambda (collector) + EventBridge Scheduler: 定期的にデータを集める
    // ------------------------------------------------------------
    const collector = new lambda.Function(this, 'CollectorFunction', {
      functionName: 'trend-bot-collector',
      runtime: lambda.Runtime.PYTHON_3_12,
      handler: 'collector.handler',
      code,
      timeout: Duration.seconds(60),
      memorySize: 256,
      environment: {
        STREAM_NAME: stream.streamName,
        SOURCES: JSON.stringify(props.sources),
      },
      logGroup: logGroup('Collector'),
    });
    stream.grantWrite(collector);

    new scheduler.Schedule(this, 'CollectSchedule', {
      scheduleName: 'trend-bot-collect',
      description: `${props.collectEveryMinutes} 分ごとにデータを収集する`,
      schedule: scheduler.ScheduleExpression.rate(Duration.minutes(props.collectEveryMinutes)),
      target: new schedulerTargets.LambdaInvoke(collector, {
        input: scheduler.ScheduleTargetInput.fromObject({}),
        retryAttempts: 0,
      }),
    });

    // ------------------------------------------------------------
    // 5. Lambda (analyzer): Kinesis → Comprehend で分析 → OpenSearch に保存
    // ------------------------------------------------------------
    const openSearchEnv = {
      OPENSEARCH_ENDPOINT: `https://${domain.domainEndpoint}`,
      SECRET_ARN: adminSecret.secretArn,
      INDEX_NAME: indexName,
    };

    const analyzer = new lambda.Function(this, 'AnalyzerFunction', {
      functionName: 'trend-bot-analyzer',
      runtime: lambda.Runtime.PYTHON_3_12,
      handler: 'analyzer.handler',
      code,
      timeout: Duration.minutes(2),
      memorySize: 256,
      environment: openSearchEnv,
      logGroup: logGroup('Analyzer'),
    });
    adminSecret.grantRead(analyzer);
    analyzer.addToRolePolicy(
      new iam.PolicyStatement({
        actions: ['comprehend:BatchDetectSentiment', 'comprehend:BatchDetectKeyPhrases'],
        resources: ['*'], // Comprehend の組み込み分析は特定のリソースを持たない
      }),
    );
    analyzer.addEventSource(
      new lambdaEventSources.KinesisEventSource(stream, {
        startingPosition: lambda.StartingPosition.TRIM_HORIZON,
        batchSize: 100,
        maxBatchingWindow: Duration.seconds(10),
        retryAttempts: 3,
      }),
    );

    // ------------------------------------------------------------
    // 6. トレンドページ用 API: API Gateway (HTTP API) + Lambda (api)
    // ------------------------------------------------------------
    const apiFunction = new lambda.Function(this, 'ApiFunction', {
      functionName: 'trend-bot-api',
      runtime: lambda.Runtime.PYTHON_3_12,
      handler: 'api.handler',
      code,
      timeout: Duration.seconds(15),
      environment: openSearchEnv,
      logGroup: logGroup('Api'),
    });
    adminSecret.grantRead(apiFunction);

    // 注意: 学習用のため認証なし。URL を他人に公開しないこと。
    const httpApi = new apigwv2.HttpApi(this, 'TrendApi', {
      apiName: 'trend-bot-api',
      corsPreflight: { allowOrigins: ['*'], allowMethods: [apigwv2.CorsHttpMethod.GET] },
    });
    httpApi.addRoutes({
      path: '/trends',
      methods: [apigwv2.HttpMethod.GET],
      integration: new HttpLambdaIntegration('TrendsIntegration', apiFunction),
    });

    // ------------------------------------------------------------
    // 7. 出力: 次の手順で使う値
    // ------------------------------------------------------------
    new CfnOutput(this, 'DashboardsUrl', { value: `https://${domain.domainEndpoint}/_dashboards` });
    new CfnOutput(this, 'AdminSecretName', { value: 'trend-bot/opensearch-admin' });
    new CfnOutput(this, 'StreamName', { value: stream.streamName });
    new CfnOutput(this, 'ApiUrl', { value: `${httpApi.apiEndpoint}/trends` });
  }
}
