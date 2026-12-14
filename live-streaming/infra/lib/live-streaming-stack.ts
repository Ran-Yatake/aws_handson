import * as path from 'path';
import { CfnOutput, Duration, Fn, RemovalPolicy, Stack, StackProps } from 'aws-cdk-lib';
import { Construct } from 'constructs';
import * as apigwv2 from 'aws-cdk-lib/aws-apigatewayv2';
import { HttpLambdaIntegration } from 'aws-cdk-lib/aws-apigatewayv2-integrations';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as ivs from 'aws-cdk-lib/aws-ivs';
import * as ivschat from 'aws-cdk-lib/aws-ivschat';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import { DynamoEventSource } from 'aws-cdk-lib/aws-lambda-event-sources';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as s3 from 'aws-cdk-lib/aws-s3';
import { ArchiveAndNotify } from './archive';

export interface LiveStreamingStackProps extends StackProps {
  /** IVS のチャンネルタイプ（BASIC / STANDARD / ADVANCED_SD / ADVANCED_HD）。入力の料金が変わる */
  readonly channelType: string;
  /** 遅延のモード（LOW = 低遅延 / NORMAL = 標準） */
  readonly latencyMode: string;
  /** 「配信が始まりました」「見逃し配信ができました」のメールを受け取るアドレス（空ならメールなし） */
  readonly notifyEmail: string;
  /** チャットで「＊」に置き換える言葉 */
  readonly ngReplaceWords: string[];
  /** 視聴者に最初に配る架空のポイント */
  readonly initialPoints: number;
  /** 応援・投票を何秒ためてから Timed Metadata にするか */
  readonly metadataBatchSeconds: number;
  /** 配信が切れてもこの秒数以内に再開すれば、同じ録画としてつなぐ */
  readonly recordingReconnectWindowSeconds: number;
  /** この分数より長い録画は MediaConvert で変換しない（費用の安全装置） */
  readonly maxArchiveMinutes: number;
}

export class LiveStreamingStack extends Stack {
  constructor(scope: Construct, id: string, props: LiveStreamingStackProps) {
    super(scope, id, props);

    const project = 'live-streaming';
    const lambdaDir = path.join(__dirname, '..', '..', 'lambda');

    // Lambda ごとに保存期間 1 週間のロググループを作り、cdk destroy で消す
    const logGroupFor = (name: string) =>
      new logs.LogGroup(this, `${name}Logs`, {
        logGroupName: `/aws/lambda/${project}-${name}`,
        retention: logs.RetentionDays.ONE_WEEK,
        removalPolicy: RemovalPolicy.DESTROY,
      });

    // ------------------------------------------------------------
    // ① S3 バケット: 録画（ivs/）と、MediaConvert で作った MP4（archives/）
    // ------------------------------------------------------------
    const bucket = new s3.Bucket(this, 'RecordingBucket', {
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL, // 公開しない（見せるときは署名付き URL）
      enforceSSL: true,
      encryption: s3.BucketEncryption.S3_MANAGED, // IVS の自動録画は SSE-S3 のバケットに書ける
      lifecycleRules: [
        // 録画の元（HLS の細かいファイル）は 7 日で自動で消す。MP4 にしたものは残す
        { id: 'expire-raw-recordings', prefix: 'ivs/', expiration: Duration.days(7) },
        { abortIncompleteMultipartUploadAfter: Duration.days(1) },
      ],
      removalPolicy: RemovalPolicy.DESTROY,
      autoDeleteObjects: true, // 学習用: cdk destroy で中身ごと消す
    });

    // ------------------------------------------------------------
    // ② DynamoDB: 投票・応援（架空のポイント）・出入り禁止・アーカイブの一覧
    // ------------------------------------------------------------
    const table = new dynamodb.TableV2(this, 'InteractionsTable', {
      tableName: `${project}-interactions`,
      partitionKey: { name: 'pk', type: dynamodb.AttributeType.STRING },
      sortKey: { name: 'sk', type: dynamodb.AttributeType.STRING },
      billing: dynamodb.Billing.onDemand(),
      timeToLiveAttribute: 'expiresAt', // 投票・応援・財布は 1 日で自動で消す
      dynamoStream: dynamodb.StreamViewType.NEW_IMAGE, // ★ 書き込みを Timed Metadata の Lambda に流す（⑧）
      removalPolicy: RemovalPolicy.DESTROY,
    });

    // ------------------------------------------------------------
    // ③ 録画の設定: 配信をそのまま S3 に HLS で保存する（IVS の機能。料金は S3 の分だけ）
    // ------------------------------------------------------------
    const recording = new ivs.CfnRecordingConfiguration(this, 'RecordingConfiguration', {
      name: `${project}-recording`,
      destinationConfiguration: { s3: { bucketName: bucket.bucketName } },
      // 配信が切れても 30 秒以内に再開すれば、同じ録画としてつなぐ（その分 Recording End は遅れる）
      recordingReconnectWindowSeconds: props.recordingReconnectWindowSeconds,
      thumbnailConfiguration: {
        recordingMode: 'INTERVAL',
        targetIntervalSeconds: 30,
        resolution: 'SD',
        storage: ['SEQUENTIAL', 'LATEST'], // 連番のサムネイルと「最新の 1 枚」
      },
      renditionConfiguration: { renditionSelection: 'ALL' },
    });

    // ------------------------------------------------------------
    // ④ チャンネルとストリームキー: OBS / ffmpeg が映像を送る先
    // ------------------------------------------------------------
    const channel = new ivs.CfnChannel(this, 'Channel', {
      name: `${project}-channel`,
      type: props.channelType, // BASIC: 変換しない（入力の料金がいちばん安い）。STANDARD: 複数の画質を作る
      latencyMode: props.latencyMode, // LOW: 低遅延（数秒）
      authorized: false, // 学習用: だれでも再生できる（署名付きの非公開チャンネルは 09 章）
      insecureIngest: false, // RTMPS（暗号化）だけを受け付ける
      containerFormat: 'TS', // MediaConvert が HLS の入力として読めるのは MPEG-TS のセグメント（07 章）
      recordingConfigurationArn: recording.attrArn,
    });
    // ★ ストリームキーは「配信用のパスワード」。値（Value）は出力に出さない。tools/stream_key.py で読む（04 章）
    const streamKey = new ivs.CfnStreamKey(this, 'StreamKey', { channelArn: channel.attrArn });

    // ------------------------------------------------------------
    // ⑤ チャットのログ: 部屋のメッセージとイベントを CloudWatch Logs に残す
    // ------------------------------------------------------------
    const chatLogGroup = new logs.LogGroup(this, 'ChatLogs', {
      // IVS Chat が書き込むためのリソースポリシーは、ログ設定を作るときに自動で付く（08 章で残るものを確認）
      logGroupName: `/aws/vendedlogs/ivschat/${project}`,
      retention: logs.RetentionDays.ONE_WEEK,
      removalPolicy: RemovalPolicy.DESTROY,
    });
    const chatLogging = new ivschat.CfnLoggingConfiguration(this, 'ChatLogging', {
      name: `${project}-chat-logs`,
      destinationConfiguration: { cloudWatchLogs: { logGroupName: chatLogGroup.logGroupName } },
    });

    // ------------------------------------------------------------
    // ⑥ メッセージレビューハンドラーと、チャットルーム
    // ------------------------------------------------------------
    const reviewFn = new lambda.Function(this, 'ChatReviewFn', {
      functionName: `${project}-chat-review`,
      runtime: lambda.Runtime.PYTHON_3_12,
      architecture: lambda.Architecture.ARM_64,
      handler: 'app.handler',
      code: lambda.Code.fromAsset(path.join(lambdaDir, 'chat_review')),
      timeout: Duration.seconds(3), // IVS Chat が待つのは 200 ミリ秒だけ。間に合わなければ fallbackResult になる
      memorySize: 512, // メモリを増やすと CPU も増え、コールドスタートが短くなる
      environment: { NG_REPLACE_WORDS: props.ngReplaceWords.join(','), MAX_LENGTH: '200' },
      logGroup: logGroupFor('chat-review'),
    });
    // IVS Chat がこの Lambda を呼べるようにする（自分のアカウントの部屋からだけ）
    const reviewPermission = new lambda.CfnPermission(this, 'ChatReviewInvokePermission', {
      action: 'lambda:InvokeFunction',
      functionName: reviewFn.functionArn,
      principal: 'ivschat.amazonaws.com',
      sourceAccount: this.account,
      sourceArn: `arn:${this.partition}:ivschat:${this.region}:${this.account}:room/*`,
    });

    const room = new ivschat.CfnRoom(this, 'ChatRoom', {
      name: `${project}-room`,
      maximumMessageLength: 200, // 1 つのメッセージの文字数の上限
      maximumMessageRatePerSecond: 10, // 部屋全体で 1 秒に 10 メッセージまで（学習用に小さく）
      messageReviewHandler: {
        uri: reviewFn.functionArn,
        fallbackResult: 'ALLOW', // Lambda が 200 ミリ秒で返せない・エラーのときは「通す」（06 章で考える）
      },
      loggingConfigurationIdentifiers: [chatLogging.attrArn],
    });
    room.addResourceDependency(reviewPermission); // 権限ができてから部屋を作る

    // ------------------------------------------------------------
    // ⑦ API: チャットトークン・応援・投票・アーカイブの一覧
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
        ROOM_ARN: room.attrArn,
        BUCKET_NAME: bucket.bucketName,
        INITIAL_POINTS: String(props.initialPoints),
        CHAT_SESSION_MINUTES: '60',
        NG_REPLACE_WORDS: props.ngReplaceWords.join(','),
      },
      logGroup: logGroupFor('api'),
    });
    table.grantReadWriteData(apiFn);
    bucket.grantRead(apiFn); // アーカイブの MP4・サムネイルの署名付き URL 用
    apiFn.addToRolePolicy(
      new iam.PolicyStatement({
        actions: ['ivschat:CreateChatToken'], // この部屋のトークンを作る権限だけ
        resources: [room.attrArn],
      }),
    );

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
      throttle: { rateLimit: 20, burstLimit: 40 }, // 認証なしの API なので、呼ばれすぎを抑える
    });
    const integration = new HttpLambdaIntegration('ApiIntegration', apiFn);
    const routes: Array<[apigwv2.HttpMethod, string]> = [
      [apigwv2.HttpMethod.POST, '/api/chat/token'],
      [apigwv2.HttpMethod.GET, '/api/wallet'],
      [apigwv2.HttpMethod.POST, '/api/cheers'],
      [apigwv2.HttpMethod.POST, '/api/votes'],
      [apigwv2.HttpMethod.GET, '/api/archives'],
      [apigwv2.HttpMethod.GET, '/api/health'],
    ];
    for (const [method, routePath] of routes) {
      httpApi.addRoutes({ path: routePath, methods: [method], integration });
    }

    // ------------------------------------------------------------
    // ⑧ Timed Metadata: DynamoDB Streams → まとめて PutMetadata（1 チャンネル 1 秒に 5 回まで）
    // ------------------------------------------------------------
    const metadataFn = new lambda.Function(this, 'MetadataFn', {
      functionName: `${project}-metadata`,
      runtime: lambda.Runtime.PYTHON_3_12,
      architecture: lambda.Architecture.ARM_64,
      handler: 'app.handler',
      code: lambda.Code.fromAsset(path.join(lambdaDir, 'metadata')),
      timeout: Duration.seconds(10),
      memorySize: 256,
      environment: { TABLE_NAME: table.tableName, CHANNEL_ARN: channel.attrArn },
      logGroup: logGroupFor('metadata'),
    });
    table.grantReadData(metadataFn);
    metadataFn.addToRolePolicy(
      new iam.PolicyStatement({ actions: ['ivs:PutMetadata'], resources: [channel.attrArn] }),
    );
    metadataFn.addEventSource(
      new DynamoEventSource(table, {
        startingPosition: lambda.StartingPosition.LATEST,
        batchSize: 100,
        maxBatchingWindow: Duration.seconds(props.metadataBatchSeconds), // ★ ここで「間引く」
        parallelizationFactor: 1, // シャードごとに同時に 1 つだけ（順番を守り、呼びすぎない）
        retryAttempts: 2,
        maxRecordAge: Duration.minutes(1), // 古い応援を後から流しても意味がないので捨てる
        // 投票（POLL）と応援（CHEER）の書き込みだけで呼ぶ（財布・アーカイブなどでは呼ばない）
        filters: [
          lambda.FilterCriteria.filter({
            dynamodb: { NewImage: { pk: { S: lambda.FilterRule.or('POLL', 'CHEER') } } },
          }),
        ],
      }),
    );

    // ------------------------------------------------------------
    // ⑨〜⑪ 通知・MediaConvert・アーカイブ（lib/archive.ts）
    // ------------------------------------------------------------
    const archive = new ArchiveAndNotify(this, 'Archive', {
      project,
      bucket,
      table,
      channelArn: channel.attrArn,
      notifyEmail: props.notifyEmail,
      maxArchiveMinutes: props.maxArchiveMinutes,
      logGroupFor,
    });

    // ------------------------------------------------------------
    // ⑫ 出力（次の章で使う値）。ストリームキーの「値」は出さない
    // ------------------------------------------------------------
    new CfnOutput(this, 'ApiUrl', { value: stage.url });
    new CfnOutput(this, 'ChannelArn', { value: channel.attrArn });
    new CfnOutput(this, 'IngestServer', { value: Fn.join('', ['rtmps://', channel.attrIngestEndpoint, ':443/app/']) });
    new CfnOutput(this, 'PlaybackUrl', { value: channel.attrPlaybackUrl });
    new CfnOutput(this, 'StreamKeyArn', { value: streamKey.attrArn });
    new CfnOutput(this, 'RoomArn', { value: room.attrArn });
    new CfnOutput(this, 'ChatEndpoint', { value: `wss://edge.ivschat.${this.region}.amazonaws.com` });
    new CfnOutput(this, 'ChatLogGroup', { value: chatLogGroup.logGroupName });
    new CfnOutput(this, 'ReviewFunctionName', { value: reviewFn.functionName });
    new CfnOutput(this, 'TableName', { value: table.tableName });
    new CfnOutput(this, 'BucketName', { value: bucket.bucketName });
    new CfnOutput(this, 'TopicArn', { value: archive.topic.topicArn });
    new CfnOutput(this, 'JobTemplateName', { value: archive.jobTemplateName });
  }
}
