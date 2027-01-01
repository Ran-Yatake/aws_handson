import * as path from 'path';
import { CfnOutput, Duration, RemovalPolicy, Stack, StackProps, Tags } from 'aws-cdk-lib';
import { Construct } from 'constructs';
import * as apigwv2 from 'aws-cdk-lib/aws-apigatewayv2';
import { HttpLambdaIntegration } from 'aws-cdk-lib/aws-apigatewayv2-integrations';
import * as apigw from 'aws-cdk-lib/aws-apigateway';
import * as cloudfront from 'aws-cdk-lib/aws-cloudfront';
import * as origins from 'aws-cdk-lib/aws-cloudfront-origins';
import * as cloudwatch from 'aws-cdk-lib/aws-cloudwatch';
import * as cwActions from 'aws-cdk-lib/aws-cloudwatch-actions';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import { SqsEventSource } from 'aws-cdk-lib/aws-lambda-event-sources';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as s3 from 'aws-cdk-lib/aws-s3';
import * as s3deploy from 'aws-cdk-lib/aws-s3-deployment';
import * as sns from 'aws-cdk-lib/aws-sns';
import * as subs from 'aws-cdk-lib/aws-sns-subscriptions';
import * as sqs from 'aws-cdk-lib/aws-sqs';

export interface CapstoneChallengeStackProps extends StackProps {
  /** アラームの通知を受け取るメールアドレス。空なら、メールの購読は作らない */
  readonly notifyEmail: string;
  /** API のスロットリング：1 秒あたりの平均のリクエスト数 */
  readonly throttleRate: number;
  /** API のスロットリング：瞬間的に受け付ける最大のリクエスト数 */
  readonly throttleBurst: number;
}

/** 総合演習の模範解答 案 A（サーバーレス）。★ 自分の設計を終えてから読んでください */
export class CapstoneChallengeStack extends Stack {
  constructor(scope: Construct, id: string, props: CapstoneChallengeStackProps) {
    super(scope, id, props);

    // ------------------------------------------------------------
    // ① 共通の設定：名前の先頭とタグ
    // ------------------------------------------------------------
    const project = 'capstone-challenge';
    Tags.of(this).add('Project', project);
    const root = path.join(__dirname, '..', '..');
    const logGroup = (cid: string, name: string) => new logs.LogGroup(this, cid, {
      logGroupName: name,
      retention: logs.RetentionDays.ONE_WEEK,
      removalPolicy: RemovalPolicy.DESTROY,
    });

    // ------------------------------------------------------------
    // ② DynamoDB テーブル：公演・席・予約を 1 つのテーブルに置く
    // ------------------------------------------------------------
    const table = new dynamodb.TableV2(this, 'Table', {
      tableName: project,
      partitionKey: { name: 'pk', type: dynamodb.AttributeType.STRING },
      sortKey: { name: 'sk', type: dynamodb.AttributeType.STRING },
      billing: dynamodb.Billing.onDemand(),
      timeToLiveAttribute: 'expiresAt', // 公演の 30 日後に、名前を含む予約を自動で消す
      pointInTimeRecoverySpecification: { pointInTimeRecoveryEnabled: true }, // うっかり消したときの備え
      globalSecondaryIndexes: [{
        indexName: 'byEvent', // スタッフ用の一覧。席の項目には eventId がないので、予約だけが入る
        partitionKey: { name: 'eventId', type: dynamodb.AttributeType.STRING },
        sortKey: { name: 'createdAt', type: dynamodb.AttributeType.STRING },
      }],
      removalPolicy: RemovalPolicy.DESTROY, // 学習用: cdk destroy でデータごと消す（本番は RETAIN）
    });

    // ------------------------------------------------------------
    // ③ 受付票の係に渡すキューと、何度やっても失敗したものをよけておく DLQ
    // ------------------------------------------------------------
    const slipDlq = new sqs.Queue(this, 'SlipDlq', {
      queueName: `${project}-slip-dlq`,
      retentionPeriod: Duration.days(14),
      enforceSSL: true,
    });
    const slipQueue = new sqs.Queue(this, 'SlipQueue', {
      queueName: `${project}-slip-queue`,
      visibilityTimeout: Duration.seconds(60), // 係の Lambda のタイムアウト（10 秒）の 6 倍
      deadLetterQueue: { queue: slipDlq, maxReceiveCount: 3 },
      enforceSSL: true,
    });

    // ------------------------------------------------------------
    // ④ 予約 API の Lambda と、最小権限
    // ------------------------------------------------------------
    const apiFn = new lambda.Function(this, 'ReservationApi', {
      functionName: `${project}-reservation-api`,
      runtime: lambda.Runtime.PYTHON_3_13,
      architecture: lambda.Architecture.ARM_64,
      handler: 'app.handler',
      code: lambda.Code.fromAsset(path.join(root, 'lambda', 'reservation_api')),
      memorySize: 512, // メモリに比例して CPU も増える。発売直後の応答を速くする
      timeout: Duration.seconds(10),
      environment: { TABLE_NAME: table.tableName, SLIP_QUEUE_URL: slipQueue.queueUrl },
      logGroup: logGroup('ReservationApiLogs', `/aws/lambda/${project}-reservation-api`),
      // ★ 予約済み同時実行数は付けない（新しいアカウントでは上限が小さく、デプロイに失敗することがある）
    });
    // 必要な操作だけを、このテーブルにだけ許可する。インデックス（一覧）は許可しない。
    // だから、もしコードに誤りがあっても、公開 API から「この公演の予約者の一覧」は引けない
    apiFn.addToRolePolicy(new iam.PolicyStatement({
      sid: 'ReservationTable',
      actions: ['dynamodb:GetItem', 'dynamodb:Query', 'dynamodb:PutItem', 'dynamodb:UpdateItem', 'dynamodb:DeleteItem'],
      resources: [table.tableArn],
    }));
    slipQueue.grantSendMessages(apiFn);

    // ------------------------------------------------------------
    // ⑤ 受付票の係の Lambda（キューから受け取る）
    // ------------------------------------------------------------
    const slipFn = new lambda.Function(this, 'SlipWorker', {
      functionName: `${project}-slip-worker`,
      runtime: lambda.Runtime.PYTHON_3_13,
      architecture: lambda.Architecture.ARM_64,
      handler: 'app.handler',
      code: lambda.Code.fromAsset(path.join(root, 'lambda', 'slip_worker')),
      memorySize: 128,
      timeout: Duration.seconds(10),
      environment: { TABLE_NAME: table.tableName, FAIL_MODE: 'off' },
      logGroup: logGroup('SlipWorkerLogs', `/aws/lambda/${project}-slip-worker`),
    });
    slipFn.addToRolePolicy(new iam.PolicyStatement({
      sid: 'MarkSlip',
      actions: ['dynamodb:UpdateItem'],
      resources: [table.tableArn],
    }));
    slipFn.addEventSource(new SqsEventSource(slipQueue, {
      batchSize: 10,
      reportBatchItemFailures: true,
      maxConcurrency: 2, // 係はゆっくりでよい。API の分の同時実行数を残しておく
    }));

    // ------------------------------------------------------------
    // ⑥ HTTP API：5 つのルートと、スロットリング付きのステージ
    // ------------------------------------------------------------
    const httpApi = new apigwv2.HttpApi(this, 'HttpApi', {
      apiName: project,
      description: 'Hotaru civic hall reservation API (no auth, for learning)',
      createDefaultStage: false,
      // Web 画面と API は同じドメイン（CloudFront）なので、CORS の設定はいらない
    });
    const integration = new HttpLambdaIntegration('ReservationIntegration', apiFn);
    const { GET, POST, DELETE } = apigwv2.HttpMethod;
    for (const [method, route] of [
      [GET, '/events'],
      [GET, '/events/{eventId}/seats'],
      [POST, '/reservations'],
      [GET, '/reservations/{reservationId}'],
      [DELETE, '/reservations/{reservationId}'],
    ] as const) {
      httpApi.addRoutes({ path: route, methods: [method], integration });
    }
    const stage = new apigwv2.HttpStage(this, 'ApiStage', {
      httpApi,
      // ★ ステージ名を api にすると、CloudFront の /api/events が、そのまま /events のルートに届く
      stageName: 'api',
      autoDeploy: true,
      throttle: { rateLimit: props.throttleRate, burstLimit: props.throttleBurst },
      accessLogSettings: {
        destination: new apigwv2.LogGroupLogDestination(logGroup('ApiAccessLogs', `/aws/apigateway/${project}`)),
        // 予約番号を残さないように、URL そのものではなくルートの名前（routeKey）を記録する
        format: apigw.AccessLogFormat.custom(JSON.stringify({
          time: '$context.requestTime',
          route: '$context.routeKey',
          status: '$context.status',
          latencyMs: '$context.responseLatency',
          integrationError: '$context.integrationErrorMessage',
          requestId: '$context.requestId',
        })),
      },
    });

    // ------------------------------------------------------------
    // ⑦ Web 画面を置く S3 バケット（非公開）
    // ------------------------------------------------------------
    const siteBucket = new s3.Bucket(this, 'SiteBucket', {
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      encryption: s3.BucketEncryption.S3_MANAGED,
      enforceSSL: true,
      removalPolicy: RemovalPolicy.DESTROY,
      autoDeleteObjects: true,
    });

    // ------------------------------------------------------------
    // ⑧ CloudFront：/ は S3、/api/* は API Gateway へ
    // ------------------------------------------------------------
    const responseHeaders = new cloudfront.ResponseHeadersPolicy(this, 'SecurityHeaders', {
      responseHeadersPolicyName: `${project}-security-headers`,
      securityHeadersBehavior: {
        contentSecurityPolicy: { contentSecurityPolicy: "default-src 'self'; frame-ancestors 'none'", override: true },
        contentTypeOptions: { override: true },
        referrerPolicy: { referrerPolicy: cloudfront.HeadersReferrerPolicy.SAME_ORIGIN, override: true },
        strictTransportSecurity: { accessControlMaxAge: Duration.days(365), override: true },
      },
    });
    const distribution = new cloudfront.Distribution(this, 'Distribution', {
      comment: project,
      defaultRootObject: 'index.html',
      defaultBehavior: {
        origin: origins.S3BucketOrigin.withOriginAccessControl(siteBucket),
        viewerProtocolPolicy: cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
        cachePolicy: cloudfront.CachePolicy.CACHING_OPTIMIZED,
        responseHeadersPolicy: responseHeaders,
      },
      additionalBehaviors: {
        '/api/*': {
          origin: new origins.HttpOrigin(`${httpApi.apiId}.execute-api.${this.region}.${this.urlSuffix}`),
          viewerProtocolPolicy: cloudfront.ViewerProtocolPolicy.HTTPS_ONLY,
          allowedMethods: cloudfront.AllowedMethods.ALLOW_ALL,
          cachePolicy: cloudfront.CachePolicy.CACHING_DISABLED, // 空席と予約は、いつも新しいものを返す
          originRequestPolicy: cloudfront.OriginRequestPolicy.ALL_VIEWER_EXCEPT_HOST_HEADER,
          responseHeadersPolicy: responseHeaders,
        },
      },
      priceClass: cloudfront.PriceClass.PRICE_CLASS_200, // 日本を含む
    });
    new s3deploy.BucketDeployment(this, 'DeploySite', {
      sources: [s3deploy.Source.asset(path.join(root, 'app'))],
      destinationBucket: siteBucket,
      cacheControl: [s3deploy.CacheControl.maxAge(Duration.minutes(1))],
      distribution, // 置き換えたら、キャッシュも消す
      logGroup: logGroup('DeploySiteLogs', `/aws/lambda/${project}-deploy-site`),
    });

    // ------------------------------------------------------------
    // ⑨ 監視：4 つのアラームと通知
    // ------------------------------------------------------------
    const alarmTopic = new sns.Topic(this, 'AlarmTopic', { topicName: `${project}-alarms` });
    if (props.notifyEmail) {
      alarmTopic.addSubscription(new subs.EmailSubscription(props.notifyEmail));
    }
    const alarm = (cid: string, name: string, metric: cloudwatch.IMetric, threshold: number) => {
      const a = new cloudwatch.Alarm(this, cid, {
        alarmName: `${project}-${name}`,
        metric,
        threshold,
        evaluationPeriods: 1,
        comparisonOperator: cloudwatch.ComparisonOperator.GREATER_THAN_OR_EQUAL_TO_THRESHOLD,
        treatMissingData: cloudwatch.TreatMissingData.NOT_BREACHING,
      });
      a.addAlarmAction(new cwActions.SnsAction(alarmTopic));
    };
    const sum = { period: Duration.minutes(1), statistic: 'Sum' };
    alarm('Api5xxAlarm', 'api-5xx', stage.metricServerError(sum), 1);
    alarm('LambdaThrottleAlarm', 'lambda-throttles', apiFn.metricThrottles(sum), 1);
    alarm('ApiSlowAlarm', 'api-slow',
      stage.metricLatency({ period: Duration.minutes(5), statistic: 'p95' }), 2000);
    alarm('SlipDlqAlarm', 'slip-dlq',
      slipDlq.metricApproximateNumberOfMessagesVisible({ period: Duration.minutes(1), statistic: 'Maximum' }), 1);

    // ------------------------------------------------------------
    // ⑩ スタッフ用の権限：予約の一覧（インデックス）を読むだけ
    // ------------------------------------------------------------
    const staffPolicy = new iam.ManagedPolicy(this, 'StaffReadPolicy', {
      managedPolicyName: `${project}-staff-read`,
      description: 'Read the reservation list of the Hotaru civic hall (staff only)',
      statements: [new iam.PolicyStatement({
        actions: ['dynamodb:Query'],
        resources: [`${table.tableArn}/index/byEvent`],
      })],
    });

    // ------------------------------------------------------------
    // ⑪ 出力
    // ------------------------------------------------------------
    new CfnOutput(this, 'SiteUrl', { value: `https://${distribution.distributionDomainName}/` });
    new CfnOutput(this, 'ApiUrl', { value: `https://${distribution.distributionDomainName}/api` });
    new CfnOutput(this, 'TableName', { value: table.tableName });
    new CfnOutput(this, 'StaffPolicyName', { value: staffPolicy.managedPolicyName });
  }
}
