import * as path from 'path';
import { Aws, CfnOutput, Duration, RemovalPolicy, Stack, StackProps } from 'aws-cdk-lib';
import { Construct } from 'constructs';
import * as apigwv2 from 'aws-cdk-lib/aws-apigatewayv2';
import { HttpLambdaIntegration } from 'aws-cdk-lib/aws-apigatewayv2-integrations';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
import * as events from 'aws-cdk-lib/aws-events';
import * as targets from 'aws-cdk-lib/aws-events-targets';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as s3 from 'aws-cdk-lib/aws-s3';
import * as ses from 'aws-cdk-lib/aws-ses';
import * as sqs from 'aws-cdk-lib/aws-sqs';
import { ClaimWorkflow } from './workflow';

export interface DocumentWorkflowStackProps extends StackProps {
  /** Bedrock のモデル（推論プロファイル ID。例: jp.anthropic.claude-haiku-5-5） */
  readonly modelId: string;
  /** モデルに渡す追加の設定（例: 思考モードをオフにする） */
  readonly modelAdditionalFields: Record<string, unknown>;
  /** 通知メールの送信元（SES で検証済みのアドレス）。空ならメールを送らない */
  readonly senderEmail: string;
  /** 確認者のメールアドレス（空なら senderEmail と同じ） */
  readonly reviewerEmail: string;
  /** SES の ID（メールアドレスの検証）を CDK で作るか（すでに手で検証したアドレスなら false） */
  readonly createEmailIdentities: boolean;
  /** 確認者の API の合言葉（空なら確認しない。学習用の簡略化） */
  readonly reviewerKey: string;
  /** アップロードできるファイルの大きさの上限（MB） */
  readonly maxUploadMB: number;
  /** 人の確認を待つ時間の上限（分） */
  readonly reviewTimeoutMinutes: number;
  /** 書類と読み取り結果を S3 に残す日数（ライフサイクルで自動削除） */
  readonly retentionDays: number;
  /** 確認画面の URL（メールに書く） */
  readonly reviewPageUrl: string;
}

export class DocumentWorkflowStack extends Stack {
  constructor(scope: Construct, id: string, props: DocumentWorkflowStackProps) {
    super(scope, id, props);

    const project = 'document-workflow';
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
    // ① S3 バケット: 書類の原本（uploads/）と読み取り結果（extracted/）
    // ------------------------------------------------------------
    const bucket = new s3.Bucket(this, 'DocumentBucket', {
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL, // 公開しない（見せるときは短い時間の署名付き URL）
      enforceSSL: true, // HTTPS 以外の通信を断る
      encryption: s3.BucketEncryption.S3_MANAGED, // 保存時の暗号化（本番では KMS の鍵も検討。07 章）
      eventBridgeEnabled: true, // ★ オブジェクトの作成イベントを EventBridge に送る
      cors: [
        {
          allowedMethods: [s3.HttpMethods.POST, s3.HttpMethods.GET],
          allowedOrigins: ['*'], // 学習用: どこからでも。本番は自分のサイトのドメインだけにする
          allowedHeaders: ['*'],
          maxAge: 300,
        },
      ],
      lifecycleRules: [
        { id: 'abort-multipart', abortIncompleteMultipartUploadAfter: Duration.days(1) },
        // ★ 保持期間: 学習用に短くしている。本番の経費の書類は、法令や社内規程で決められた期間（年単位）残す
        { id: 'expire-uploads', prefix: 'uploads/', expiration: Duration.days(props.retentionDays) },
        { id: 'expire-extracted', prefix: 'extracted/', expiration: Duration.days(props.retentionDays) },
      ],
      removalPolicy: RemovalPolicy.DESTROY,
      autoDeleteObjects: true, // 学習用: cdk destroy で中身ごと消す
    });

    // ------------------------------------------------------------
    // ② DynamoDB: 申請・明細・監査ログ・二重提出のキーを 1 つのテーブルに入れる
    // ------------------------------------------------------------
    const table = new dynamodb.TableV2(this, 'ClaimsTable', {
      tableName: `${project}-claims`,
      partitionKey: { name: 'pk', type: dynamodb.AttributeType.STRING },
      sortKey: { name: 'sk', type: dynamodb.AttributeType.STRING },
      billing: dynamodb.Billing.onDemand(),
      timeToLiveAttribute: 'expiresAt', // アップロードされなかった申請を自動で消す
      // 確認者の画面で「確認待ちの一覧」を出すための索引（status を持つ META の項目だけが入る）
      globalSecondaryIndexes: [
        {
          indexName: 'byStatus',
          partitionKey: { name: 'status', type: dynamodb.AttributeType.STRING },
          sortKey: { name: 'updatedAt', type: dynamodb.AttributeType.STRING },
        },
      ],
      removalPolicy: RemovalPolicy.DESTROY, // 学習用: cdk destroy でデータごと消す
    });

    // ------------------------------------------------------------
    // ③ 共通のレイヤー（規程のルール・項目の取り出し）と、読み取りの Lambda 2 つ
    // ------------------------------------------------------------
    const commonLayer = new lambda.LayerVersion(this, 'CommonLayer', {
      layerVersionName: `${project}-common`,
      code: lambda.Code.fromAsset(path.join(lambdaDir, 'common'), { exclude: ['**/__pycache__/**'] }),
      compatibleRuntimes: [lambda.Runtime.PYTHON_3_12],
      compatibleArchitectures: [lambda.Architecture.ARM_64],
      description: 'expense_rules.py (M-01 policy checks) and doc_fields.py (OCR parsing / confidence)',
      removalPolicy: RemovalPolicy.DESTROY,
    });
    const fnDefaults = {
      runtime: lambda.Runtime.PYTHON_3_12,
      architecture: lambda.Architecture.ARM_64,
      handler: 'app.handler',
      layers: [commonLayer],
    };
    const codeOf = (name: string) =>
      lambda.Code.fromAsset(path.join(lambdaDir, name), { exclude: ['**/__pycache__/**'] });

    // 方式 A: Textract（OCR・表・レイアウト）
    const ocrFn = new lambda.Function(this, 'OcrFn', {
      ...fnDefaults,
      functionName: `${project}-ocr`,
      code: codeOf('ocr'),
      timeout: Duration.seconds(30),
      memorySize: 512,
      environment: { BUCKET_NAME: bucket.bucketName, TEXTRACT_FEATURES: 'TABLES,LAYOUT' },
      logGroup: logGroupFor('ocr'),
    });
    ocrFn.addToRolePolicy(new iam.PolicyStatement({ actions: ['textract:AnalyzeDocument'], resources: ['*'] }));
    bucket.grantRead(ocrFn, 'uploads/*'); // Textract は「呼び出した Lambda の権限」で S3 の書類を読む
    bucket.grantPut(ocrFn, 'extracted/*');

    // 方式 B: Bedrock（Claude に画像・PDF を渡して JSON にする）
    const modelProfileArn = `arn:aws:bedrock:${Aws.REGION}:${Aws.ACCOUNT_ID}:inference-profile/${props.modelId}`;
    const baseModelId = props.modelId.replace(/^(us|eu|apac|jp|au|ca|us-gov|global)\./, '');
    const extractFn = new lambda.Function(this, 'ExtractFn', {
      ...fnDefaults,
      functionName: `${project}-extract`,
      code: codeOf('extract'),
      timeout: Duration.seconds(90), // 生成 AI の応答は数秒〜数十秒かかることがある
      memorySize: 512,
      environment: {
        BUCKET_NAME: bucket.bucketName,
        MODEL_ID: props.modelId,
        ADDITIONAL_MODEL_FIELDS: JSON.stringify(props.modelAdditionalFields),
        MAX_TOKENS: '2000',
      },
      logGroup: logGroupFor('extract'),
    });
    // 推論プロファイルと、ルーティング先の各リージョンの元のモデルの両方に権限が必要
    extractFn.addToRolePolicy(
      new iam.PolicyStatement({
        actions: ['bedrock:InvokeModel'],
        resources: [modelProfileArn, `arn:aws:bedrock:*::foundation-model/${baseModelId}`],
      }),
    );
    bucket.grantRead(extractFn, 'uploads/*');
    bucket.grantPut(extractFn, 'extracted/*');

    // ------------------------------------------------------------
    // ④ 検証の Lambda（2 つの結果をまとめ、規程のルールと二重提出をチェックする）
    // ------------------------------------------------------------
    const validateFn = new lambda.Function(this, 'ValidateFn', {
      ...fnDefaults,
      functionName: `${project}-validate`,
      code: codeOf('validate'),
      timeout: Duration.seconds(30),
      memorySize: 256,
      environment: { TABLE_NAME: table.tableName, BUCKET_NAME: bucket.bucketName },
      logGroup: logGroupFor('validate'),
    });
    table.grantReadWriteData(validateFn);
    bucket.grantRead(validateFn, 'uploads/*');
    bucket.grantRead(validateFn, 'extracted/*');

    // ------------------------------------------------------------
    // ⑤ SES: 通知メールの送信元・確認者のアドレスの検証（メールアドレスの ID）
    // ------------------------------------------------------------
    const reviewerEmail = props.reviewerEmail || props.senderEmail;
    if (props.senderEmail && props.createEmailIdentities) {
      // デプロイすると、このアドレスに「確認のメール」が届く（リンクを開くと検証済みになる。03 章）
      new ses.EmailIdentity(this, 'SenderIdentity', { identity: ses.Identity.email(props.senderEmail) });
      if (reviewerEmail !== props.senderEmail) {
        new ses.EmailIdentity(this, 'ReviewerIdentity', { identity: ses.Identity.email(reviewerEmail) });
      }
    }

    // ------------------------------------------------------------
    // ⑥〜⑨ Step Functions のワークフロー（lib/workflow.ts）
    // ------------------------------------------------------------
    const workflow = new ClaimWorkflow(this, 'Workflow', {
      project,
      table,
      ocrFn,
      extractFn,
      validateFn,
      senderEmail: props.senderEmail,
      reviewerEmail,
      reviewTimeoutMinutes: props.reviewTimeoutMinutes,
      reviewPageUrl: props.reviewPageUrl,
    });
    const stateMachine = workflow.stateMachine;

    // ------------------------------------------------------------
    // ⑩ API（申請者と確認者）
    // ------------------------------------------------------------
    const apiFn = new lambda.Function(this, 'ApiFn', {
      ...fnDefaults,
      functionName: `${project}-api`,
      code: codeOf('api'),
      timeout: Duration.seconds(15),
      memorySize: 256,
      environment: {
        TABLE_NAME: table.tableName,
        BUCKET_NAME: bucket.bucketName,
        MAX_UPLOAD_BYTES: String(maxUploadBytes),
        UPLOAD_URL_EXPIRES: '300',
        // 学習用: 合言葉を環境変数に入れている（コンソールで見える）。本番は Cognito などの認証にする
        REVIEWER_KEY: props.reviewerKey,
      },
      logGroup: logGroupFor('api'),
    });
    table.grantReadWriteData(apiFn);
    bucket.grantPut(apiFn, 'uploads/*'); // 署名付き URL（アップロード）は、この Lambda の権限で署名される
    bucket.grantRead(apiFn, 'uploads/*'); // 確認画面で元の書類を見せる
    bucket.grantRead(apiFn, 'extracted/*'); // OCR の行（枠の位置）を見せる
    stateMachine.grantTaskResponse(apiFn); // ★ SendTaskSuccess / SendTaskFailure（ワークフローを再開する）

    const httpApi = new apigwv2.HttpApi(this, 'HttpApi', {
      apiName: `${project}-api`,
      createDefaultStage: false,
      corsPreflight: {
        allowOrigins: ['*'], // 学習用: 手元の画面（localhost）から呼べるように
        allowMethods: [apigwv2.CorsHttpMethod.GET, apigwv2.CorsHttpMethod.POST],
        allowHeaders: ['content-type', 'x-reviewer-key'],
        maxAge: Duration.minutes(10),
      },
    });
    const stage = new apigwv2.HttpStage(this, 'DefaultStage', {
      httpApi,
      stageName: '$default',
      autoDeploy: true,
      throttle: { rateLimit: 10, burstLimit: 20 }, // 認証の弱い API なので、呼ばれすぎを抑える
    });
    const integration = new HttpLambdaIntegration('ApiIntegration', apiFn);
    const routes: Array<[apigwv2.HttpMethod, string]> = [
      [apigwv2.HttpMethod.POST, '/api/claims'],
      [apigwv2.HttpMethod.GET, '/api/claims/{claimId}'],
      [apigwv2.HttpMethod.GET, '/api/review/claims'],
      [apigwv2.HttpMethod.GET, '/api/review/claims/{claimId}'],
      [apigwv2.HttpMethod.POST, '/api/review/claims/{claimId}/check'],
      [apigwv2.HttpMethod.POST, '/api/review/claims/{claimId}/decision'],
      [apigwv2.HttpMethod.GET, '/api/health'],
    ];
    for (const [method, routePath] of routes) {
      httpApi.addRoutes({ path: routePath, methods: [method], integration });
    }

    // ------------------------------------------------------------
    // ⑪ EventBridge のルール: uploads/ に書類が置かれたら、ワークフローを起動する
    // ------------------------------------------------------------
    const eventsDlq = new sqs.Queue(this, 'EventsDlq', {
      queueName: `${project}-events-dlq`,
      retentionPeriod: Duration.days(14),
      removalPolicy: RemovalPolicy.DESTROY,
    });
    const rule = new events.Rule(this, 'UploadedRule', {
      ruleName: `${project}-uploaded`,
      description: 'Start the claim workflow when a document is created under uploads/',
      eventPattern: {
        source: ['aws.s3'],
        detailType: ['Object Created'],
        detail: {
          bucket: { name: [bucket.bucketName] },
          object: { key: events.Match.prefix('uploads/') }, // extracted/ では起動しない（無限ループの防止）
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
    // ⑫ 出力（次の章で使う値）
    // ------------------------------------------------------------
    new CfnOutput(this, 'ApiUrl', { value: stage.url });
    new CfnOutput(this, 'BucketName', { value: bucket.bucketName });
    new CfnOutput(this, 'TableName', { value: table.tableName });
    new CfnOutput(this, 'StateMachineArn', { value: stateMachine.stateMachineArn });
    new CfnOutput(this, 'ModelId', { value: props.modelId });
    new CfnOutput(this, 'SenderEmail', { value: props.senderEmail || '(none)' });
    new CfnOutput(this, 'ReviewerKeyRequired', { value: props.reviewerKey ? 'yes' : 'no' });
    new CfnOutput(this, 'EventsDlqUrl', { value: eventsDlq.queueUrl });
  }
}
