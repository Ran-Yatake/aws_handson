import * as fs from 'fs';
import * as path from 'path';
import { CfnOutput, Duration, RemovalPolicy, Stack, StackProps } from 'aws-cdk-lib';
import { Construct } from 'constructs';
import * as apigwv2 from 'aws-cdk-lib/aws-apigatewayv2';
import { HttpLambdaIntegration } from 'aws-cdk-lib/aws-apigatewayv2-integrations';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
import * as events from 'aws-cdk-lib/aws-events';
import * as targets from 'aws-cdk-lib/aws-events-targets';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import { SqsEventSource } from 'aws-cdk-lib/aws-lambda-event-sources';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as s3 from 'aws-cdk-lib/aws-s3';
import * as sns from 'aws-cdk-lib/aws-sns';
import * as subs from 'aws-cdk-lib/aws-sns-subscriptions';
import * as sqs from 'aws-cdk-lib/aws-sqs';
import { ImageWorkflow } from './workflow';

export interface ImagePipelineStackProps extends StackProps {
  /** 確認待ち・失敗を知らせる管理者のメールアドレス（空ならメールの通知なし） */
  readonly adminEmail: string;
  /** アップロードできるファイルの大きさの上限（MB）。Rekognition の S3 画像の上限（5 MB）以下にする */
  readonly maxUploadMB: number;
  /** サムネイルを作る画像の画素数の上限（幅 × 高さ） */
  readonly maxPixels: number;
  /** 人の確認を待つ時間の上限（分） */
  readonly reviewTimeoutMinutes: number;
  readonly defaultReviewThreshold: number;
  readonly defaultRejectThreshold: number;
  readonly defaultReviewLabels: string[];
  /** Pillow のレイヤーのフォルダ（02 章で tools/build_layer.py が作る） */
  readonly pillowLayerDir: string;
}

export class ImagePipelineStack extends Stack {
  constructor(scope: Construct, id: string, props: ImagePipelineStackProps) {
    super(scope, id, props);

    const project = 'image-pipeline';
    const lambdaDir = path.join(__dirname, '..', '..', 'lambda');
    const maxUploadBytes = Math.round(props.maxUploadMB * 1024 * 1024);

    // Lambda ごとに保存期間 1 週間のロググループを作り、cdk destroy で消す
    const logGroupFor = (name: string) =>
      new logs.LogGroup(this, `${name}Logs`, {
        logGroupName: `/aws/lambda/${project}-${name}`,
        retention: logs.RetentionDays.ONE_WEEK,
        removalPolicy: RemovalPolicy.DESTROY,
      });

    // ------------------------------------------------------------
    // ① S3 バケット: 元の画像（uploads/）とサムネイル（thumbnails/）
    // ------------------------------------------------------------
    const bucket = new s3.Bucket(this, 'ImageBucket', {
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL, // 公開しない（見せるときは署名付き URL）
      enforceSSL: true,
      encryption: s3.BucketEncryption.S3_MANAGED,
      eventBridgeEnabled: true, // ★ バケットのイベントを EventBridge に送る
      // ブラウザから直接アップロード（POST）・表示（GET）するための CORS
      cors: [
        {
          allowedMethods: [s3.HttpMethods.POST, s3.HttpMethods.GET],
          allowedOrigins: ['*'], // 学習用: どこからでも。本番は自分のサイトのドメインだけにする
          allowedHeaders: ['*'],
          maxAge: 300,
        },
      ],
      lifecycleRules: [{ abortIncompleteMultipartUploadAfter: Duration.days(1) }],
      removalPolicy: RemovalPolicy.DESTROY,
      autoDeleteObjects: true, // 学習用: cdk destroy で中身ごと消す
    });

    // ------------------------------------------------------------
    // ② DynamoDB: 画像の状態・新着フィード・設定を 1 つのテーブルに入れる
    // ------------------------------------------------------------
    const table = new dynamodb.TableV2(this, 'ImagesTable', {
      tableName: `${project}-images`,
      partitionKey: { name: 'pk', type: dynamodb.AttributeType.STRING },
      sortKey: { name: 'sk', type: dynamodb.AttributeType.STRING },
      billing: dynamodb.Billing.onDemand(),
      timeToLiveAttribute: 'expiresAt', // アップロードされなかった項目・古いフィードを自動で消す
      removalPolicy: RemovalPolicy.DESTROY, // 学習用: cdk destroy でデータごと消す
    });

    // ------------------------------------------------------------
    // ③ サムネイルを作る Lambda と、Pillow のレイヤー
    // ------------------------------------------------------------
    const layerDir = path.resolve(__dirname, '..', props.pillowLayerDir);
    if (!fs.existsSync(path.join(layerDir, 'python', 'PIL'))) {
      throw new Error(
        `Pillow のレイヤーが見つかりません: ${layerDir}\n` +
          '02 章の手順で、tools フォルダから「python build_layer.py」を実行してください（Docker は不要です）。',
      );
    }
    const pillowLayer = new lambda.LayerVersion(this, 'PillowLayer', {
      layerVersionName: `${project}-pillow`,
      code: lambda.Code.fromAsset(layerDir, { exclude: ['requirements.txt', 'README.md'] }),
      compatibleRuntimes: [lambda.Runtime.PYTHON_3_12],
      compatibleArchitectures: [lambda.Architecture.ARM_64],
      description: 'Pillow (manylinux aarch64 wheel) for the thumbnail function',
      removalPolicy: RemovalPolicy.DESTROY,
    });

    const thumbnailFn = new lambda.Function(this, 'ThumbnailFn', {
      functionName: `${project}-thumbnail`,
      runtime: lambda.Runtime.PYTHON_3_12,
      architecture: lambda.Architecture.ARM_64, // レイヤーの Pillow も arm64（aarch64）用
      handler: 'app.handler',
      code: lambda.Code.fromAsset(path.join(lambdaDir, 'thumbnail')),
      layers: [pillowLayer],
      timeout: Duration.seconds(30),
      memorySize: 1024, // 画像の展開はメモリを使う。メモリを増やすと CPU も増える
      environment: { MAX_PIXELS: String(props.maxPixels), THUMB_SIZE: '320' },
      logGroup: logGroupFor('thumbnail'),
    });
    bucket.grantRead(thumbnailFn, 'uploads/*');
    bucket.grantPut(thumbnailFn, 'thumbnails/*');

    // ------------------------------------------------------------
    // ④ 通知: SNS トピック → SQS（+ DLQ）→ 新着フィードの Lambda、管理者へのメール
    // ------------------------------------------------------------
    const topic = new sns.Topic(this, 'EventsTopic', {
      topicName: `${project}-events`,
      displayName: 'Image pipeline',
    });

    // 3 回受け取っても処理できなかったメッセージは DLQ へ
    const feedDlq = new sqs.Queue(this, 'FeedDlq', {
      queueName: `${project}-feed-dlq`,
      retentionPeriod: Duration.days(14),
      removalPolicy: RemovalPolicy.DESTROY,
    });
    const feedQueue = new sqs.Queue(this, 'FeedQueue', {
      queueName: `${project}-feed`,
      visibilityTimeout: Duration.seconds(60), // Lambda のタイムアウト（10 秒）の 6 倍
      retentionPeriod: Duration.days(4),
      deadLetterQueue: { queue: feedDlq, maxReceiveCount: 3 },
      removalPolicy: RemovalPolicy.DESTROY,
    });

    // ファンアウト: 「公開した」だけを SQS へ（フィルターポリシー）。本文はそのまま（raw）届ける
    topic.addSubscription(
      new subs.SqsSubscription(feedQueue, {
        rawMessageDelivery: true,
        filterPolicy: { type: sns.SubscriptionFilter.stringFilter({ allowlist: ['PUBLISHED'] }) },
      }),
    );
    // 管理者へのメール: 「確認待ち」と「失敗」だけ
    if (props.adminEmail) {
      topic.addSubscription(
        new subs.EmailSubscription(props.adminEmail, {
          filterPolicy: { type: sns.SubscriptionFilter.stringFilter({ allowlist: ['REVIEW_REQUESTED', 'FAILED'] }) },
        }),
      );
    }

    const feedFn = new lambda.Function(this, 'FeedFn', {
      functionName: `${project}-feed`,
      runtime: lambda.Runtime.PYTHON_3_12,
      architecture: lambda.Architecture.ARM_64,
      handler: 'app.handler',
      code: lambda.Code.fromAsset(path.join(lambdaDir, 'feed')),
      timeout: Duration.seconds(10),
      memorySize: 128,
      environment: { TABLE_NAME: table.tableName, FEED_TTL_DAYS: '7' },
      logGroup: logGroupFor('feed'),
    });
    table.grantReadWriteData(feedFn);
    feedFn.addEventSource(
      new SqsEventSource(feedQueue, {
        batchSize: 5,
        reportBatchItemFailures: true, // 失敗したメッセージだけをキューに戻す
      }),
    );

    // ------------------------------------------------------------
    // ⑤ API: 署名付き URL（POST ポリシー）の発行・状態の確認・新着フィード
    // ------------------------------------------------------------
    const apiFn = new lambda.Function(this, 'ApiFn', {
      functionName: `${project}-api`,
      runtime: lambda.Runtime.PYTHON_3_12,
      architecture: lambda.Architecture.ARM_64,
      handler: 'app.handler',
      code: lambda.Code.fromAsset(path.join(lambdaDir, 'api')),
      timeout: Duration.seconds(10),
      memorySize: 256,
      environment: {
        TABLE_NAME: table.tableName,
        BUCKET_NAME: bucket.bucketName,
        MAX_UPLOAD_BYTES: String(maxUploadBytes),
        UPLOAD_URL_EXPIRES: '300', // 署名付き URL の有効期限（秒）
      },
      logGroup: logGroupFor('api'),
    });
    table.grantReadWriteData(apiFn);
    bucket.grantPut(apiFn, 'uploads/*'); // 署名付き URL は「この Lambda の権限」で署名される
    bucket.grantRead(apiFn, 'thumbnails/*'); // サムネイルを見せる署名付き URL 用

    const httpApi = new apigwv2.HttpApi(this, 'HttpApi', {
      apiName: `${project}-api`,
      createDefaultStage: false,
      corsPreflight: {
        allowOrigins: ['*'], // 学習用: 手元の画面（localhost）から呼べるように
        allowMethods: [apigwv2.CorsHttpMethod.GET, apigwv2.CorsHttpMethod.POST],
        allowHeaders: ['content-type'],
        maxAge: Duration.minutes(10),
      },
    });
    const stage = new apigwv2.HttpStage(this, 'DefaultStage', {
      httpApi,
      stageName: '$default',
      autoDeploy: true,
      throttle: { rateLimit: 10, burstLimit: 20 }, // 認証なしの API なので、呼ばれすぎを抑える
    });
    const integration = new HttpLambdaIntegration('ApiIntegration', apiFn);
    const routes: Array<[apigwv2.HttpMethod, string]> = [
      [apigwv2.HttpMethod.POST, '/api/uploads'],
      [apigwv2.HttpMethod.GET, '/api/images/{imageId}'],
      [apigwv2.HttpMethod.GET, '/api/feed'],
      [apigwv2.HttpMethod.GET, '/api/health'],
    ];
    for (const [method, routePath] of routes) {
      httpApi.addRoutes({ path: routePath, methods: [method], integration });
    }

    // ------------------------------------------------------------
    // ⑥〜⑨ Step Functions のワークフロー（lib/workflow.ts）
    // ------------------------------------------------------------
    const workflow = new ImageWorkflow(this, 'Workflow', {
      project,
      bucket,
      table,
      topic,
      thumbnailFn,
      reviewTimeoutMinutes: props.reviewTimeoutMinutes,
      defaultReviewThreshold: props.defaultReviewThreshold,
      defaultRejectThreshold: props.defaultRejectThreshold,
      defaultReviewLabels: props.defaultReviewLabels,
    });
    const stateMachine = workflow.stateMachine;

    // ------------------------------------------------------------
    // ⑩ EventBridge のルール: uploads/ に画像が置かれたら、ワークフローを起動する
    // ------------------------------------------------------------
    // ワークフローを起動できなかったイベントを入れておく DLQ
    const eventsDlq = new sqs.Queue(this, 'EventsDlq', {
      queueName: `${project}-events-dlq`,
      retentionPeriod: Duration.days(14),
      removalPolicy: RemovalPolicy.DESTROY,
    });
    const rule = new events.Rule(this, 'UploadedRule', {
      ruleName: `${project}-uploaded`,
      description: 'Start the image workflow when an object is created under uploads/',
      eventPattern: {
        source: ['aws.s3'],
        detailType: ['Object Created'],
        detail: {
          bucket: { name: [bucket.bucketName] },
          object: { key: events.Match.prefix('uploads/') }, // thumbnails/ では起動しない（無限ループの防止）
        },
      },
    });
    rule.addTarget(
      new targets.SfnStateMachine(stateMachine, {
        deadLetterQueue: eventsDlq,
        retryAttempts: 3,
        maxEventAge: Duration.hours(1),
      }),
    );

    // ------------------------------------------------------------
    // ⑪ 出力（次の章で使う値）
    // ------------------------------------------------------------
    new CfnOutput(this, 'ApiUrl', { value: stage.url });
    new CfnOutput(this, 'BucketName', { value: bucket.bucketName });
    new CfnOutput(this, 'TableName', { value: table.tableName });
    new CfnOutput(this, 'StateMachineArn', { value: stateMachine.stateMachineArn });
    new CfnOutput(this, 'TopicArn', { value: topic.topicArn });
    new CfnOutput(this, 'FeedQueueUrl', { value: feedQueue.queueUrl });
    new CfnOutput(this, 'FeedDlqUrl', { value: feedDlq.queueUrl });
    new CfnOutput(this, 'EventsDlqUrl', { value: eventsDlq.queueUrl });
  }
}
