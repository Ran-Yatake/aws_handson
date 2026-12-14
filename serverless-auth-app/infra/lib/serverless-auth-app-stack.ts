import * as path from 'path';
import { CfnOutput, Duration, RemovalPolicy, Stack, StackProps } from 'aws-cdk-lib';
import { Construct } from 'constructs';
import * as apigwv2 from 'aws-cdk-lib/aws-apigatewayv2';
import { HttpUserPoolAuthorizer } from 'aws-cdk-lib/aws-apigatewayv2-authorizers';
import { HttpLambdaIntegration } from 'aws-cdk-lib/aws-apigatewayv2-integrations';
import * as cloudfront from 'aws-cdk-lib/aws-cloudfront';
import * as origins from 'aws-cdk-lib/aws-cloudfront-origins';
import * as cognito from 'aws-cdk-lib/aws-cognito';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as s3 from 'aws-cdk-lib/aws-s3';
import * as s3deploy from 'aws-cdk-lib/aws-s3-deployment';

export interface ServerlessAuthAppStackProps extends StackProps {
  /** Cognito のドメインのプレフィックス（リージョン内で世界に 1 つ。aws・amazon・cognito は使えない） */
  readonly cognitoDomainPrefix: string;
  /** MFA の設定: OFF / OPTIONAL / REQUIRED */
  readonly mfa: string;
  /** API Gateway のステージ全体のスロットリング（1 秒あたりの平均） */
  readonly apiThrottleRate: number;
  /** API Gateway のステージ全体のスロットリング（瞬間的な上限） */
  readonly apiThrottleBurst: number;
  /** CloudFront に付ける WAF のウェブ ACL の ARN（us-east-1）。なければ WAF なし */
  readonly webAclArn?: string;
}

export class ServerlessAuthAppStack extends Stack {
  constructor(scope: Construct, id: string, props: ServerlessAuthAppStackProps) {
    super(scope, id, props);

    const project = 'serverless-auth-app';
    const lambdaDir = path.join(__dirname, '..', '..', 'lambda');
    const webDir = path.join(__dirname, '..', '..', 'web');
    const cognitoDomainUrl = `https://${props.cognitoDomainPrefix}.auth.${this.region}.amazoncognito.com`;

    // Lambda ごとに保存期間 1 週間のロググループを作り、cdk destroy で消す
    const logGroupFor = (name: string) =>
      new logs.LogGroup(this, `${name}Logs`, {
        logGroupName: `/aws/lambda/${project}-${name}`,
        retention: logs.RetentionDays.ONE_WEEK,
        removalPolicy: RemovalPolicy.DESTROY,
      });

    // ------------------------------------------------------------
    // ① DynamoDB: すべてのデータを 1 つのテーブルに入れる（シングルテーブル設計）
    // ------------------------------------------------------------
    const table = new dynamodb.TableV2(this, 'MainTable', {
      tableName: `${project}-main`,
      partitionKey: { name: 'PK', type: dynamodb.AttributeType.STRING },
      sortKey: { name: 'SK', type: dynamodb.AttributeType.STRING },
      billing: dynamodb.Billing.onDemand(),
      // GSI1: 「ユーザーから見た一覧」（自分のボード・自分のタスク）と、メールアドレスでの検索に使う
      globalSecondaryIndexes: [
        {
          indexName: 'GSI1',
          partitionKey: { name: 'GSI1PK', type: dynamodb.AttributeType.STRING },
          sortKey: { name: 'GSI1SK', type: dynamodb.AttributeType.STRING },
        },
      ],
      removalPolicy: RemovalPolicy.DESTROY, // 学習用: cdk destroy でデータごと消す
    });

    // ------------------------------------------------------------
    // ② Cognito ユーザープール: サインアップ・サインイン・メールの確認・MFA
    // ------------------------------------------------------------
    // サインアップの確認が終わったら、プロフィールを DynamoDB に書く Lambda
    const postConfirmationFn = new lambda.Function(this, 'PostConfirmationFn', {
      functionName: `${project}-post-confirmation`,
      runtime: lambda.Runtime.PYTHON_3_12,
      architecture: lambda.Architecture.ARM_64,
      handler: 'post_confirmation.handler',
      code: lambda.Code.fromAsset(path.join(lambdaDir, 'triggers')),
      timeout: Duration.seconds(10),
      memorySize: 128,
      environment: { TABLE_NAME: table.tableName },
      logGroup: logGroupFor('post-confirmation'),
    });
    table.grantWriteData(postConfirmationFn);

    const mfa = props.mfa === 'REQUIRED' ? cognito.Mfa.REQUIRED : props.mfa === 'OFF' ? cognito.Mfa.OFF : cognito.Mfa.OPTIONAL;

    const userPool = new cognito.UserPool(this, 'UserPool', {
      userPoolName: `${project}-users`,
      featurePlan: cognito.FeaturePlan.ESSENTIALS, // マネージドログイン・リフレッシュトークンのローテーションに必要
      selfSignUpEnabled: true, // だれでもサインアップできる（掲示板に入れるかは別。⑤ の Lambda で判断する）
      signInAliases: { email: true }, // メールアドレスでサインインする
      autoVerify: { email: true }, // サインアップ時に確認コードをメールで送る
      standardAttributes: { email: { required: true, mutable: true } },
      passwordPolicy: {
        minLength: 12,
        requireLowercase: true,
        requireUppercase: true,
        requireDigits: true,
        requireSymbols: false,
        tempPasswordValidity: Duration.days(3),
      },
      mfa,
      mfaSecondFactor: { otp: true, sms: false }, // 認証アプリ（TOTP）だけ。SMS は費用がかかるので使わない
      accountRecovery: cognito.AccountRecovery.EMAIL_ONLY,
      email: cognito.UserPoolEmail.withCognito(), // 既定のメール送信（1 日の送信数に上限あり）
      lambdaTriggers: { postConfirmation: postConfirmationFn },
      removalPolicy: RemovalPolicy.DESTROY, // 学習用: 登録したユーザーごと消す
    });

    // ------------------------------------------------------------
    // ③ ユーザープールのグループ: サイト全体の「運営者」
    // ------------------------------------------------------------
    // ボードの中の役割（admin / member）は DynamoDB で管理し、サイト全体の役割は Cognito のグループで管理する
    new cognito.UserPoolGroup(this, 'ModeratorsGroup', {
      userPool,
      groupName: 'moderators',
      description: 'Site moderators: can list all boards and delete any post',
      precedence: 0,
    });

    // ------------------------------------------------------------
    // ④ Lambda: API の本体。トークンのクレームから本人を特定し、認可をチェックする
    // ------------------------------------------------------------
    const apiFn = new lambda.Function(this, 'ApiFn', {
      functionName: `${project}-api`,
      runtime: lambda.Runtime.PYTHON_3_12,
      architecture: lambda.Architecture.ARM_64,
      handler: 'app.handler',
      code: lambda.Code.fromAsset(path.join(lambdaDir, 'api')),
      timeout: Duration.seconds(10),
      memorySize: 256,
      environment: { TABLE_NAME: table.tableName, MODERATOR_GROUP: 'moderators' },
      logGroup: logGroupFor('api'),
    });
    table.grantReadWriteData(apiFn); // このテーブル（と GSI）だけ

    // ------------------------------------------------------------
    // ⑤ 画面を置く S3 バケット・HTTP API の入れ物・CloudFront
    // ------------------------------------------------------------
    // 画面のファイルを置くバケット（公開しない）
    const siteBucket = new s3.Bucket(this, 'SiteBucket', {
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL, // 直接は公開しない（CloudFront からだけ読む）
      enforceSSL: true,
      encryption: s3.BucketEncryption.S3_MANAGED,
      removalPolicy: RemovalPolicy.DESTROY,
      autoDeleteObjects: true, // 学習用: cdk destroy で中身ごと消す
    });

    // HTTP API（ルートは ⑦ で足す）。CloudFront から /api/* をここに転送する
    const httpApi = new apigwv2.HttpApi(this, 'HttpApi', {
      apiName: `${project}-api`,
      createDefaultStage: false, // ステージは下で、スロットリング付きで作る
    });
    const stage = new apigwv2.HttpStage(this, 'DefaultStage', {
      httpApi,
      stageName: '$default',
      autoDeploy: true,
      // CloudFront を通らずに直接呼ばれたときの「最後の砦」
      throttle: { rateLimit: props.apiThrottleRate, burstLimit: props.apiThrottleBurst },
    });

    // 画面に付けるセキュリティヘッダー（CSP で、読み込めるスクリプトと通信先を絞る）
    const headersPolicy = new cloudfront.ResponseHeadersPolicy(this, 'SecurityHeaders', {
      responseHeadersPolicyName: `${project}-security-headers`,
      securityHeadersBehavior: {
        contentSecurityPolicy: {
          contentSecurityPolicy: [
            "default-src 'self'",
            "script-src 'self'",
            "style-src 'self'",
            "img-src 'self' data:",
            `connect-src 'self' ${cognitoDomainUrl}`,
            "frame-ancestors 'none'",
            "base-uri 'self'",
            "form-action 'self'",
            "object-src 'none'",
          ].join('; '),
          override: true,
        },
        strictTransportSecurity: { accessControlMaxAge: Duration.days(365), includeSubdomains: true, override: true },
        contentTypeOptions: { override: true },
        frameOptions: { frameOption: cloudfront.HeadersFrameOption.DENY, override: true },
        referrerPolicy: { referrerPolicy: cloudfront.HeadersReferrerPolicy.NO_REFERRER, override: true },
      },
    });

    const distribution = new cloudfront.Distribution(this, 'Distribution', {
      comment: `${project} site and API`,
      defaultRootObject: 'index.html',
      // 画面: S3 から OAC で読む
      defaultBehavior: {
        origin: origins.S3BucketOrigin.withOriginAccessControl(siteBucket),
        viewerProtocolPolicy: cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
        cachePolicy: cloudfront.CachePolicy.CACHING_OPTIMIZED,
        responseHeadersPolicy: headersPolicy,
      },
      additionalBehaviors: {
        // API: キャッシュせず、Authorization ヘッダーも含めて API Gateway に転送する
        '/api/*': {
          origin: new origins.HttpOrigin(`${httpApi.apiId}.execute-api.${this.region}.amazonaws.com`),
          viewerProtocolPolicy: cloudfront.ViewerProtocolPolicy.HTTPS_ONLY,
          allowedMethods: cloudfront.AllowedMethods.ALLOW_ALL,
          cachePolicy: cloudfront.CachePolicy.CACHING_DISABLED,
          originRequestPolicy: cloudfront.OriginRequestPolicy.ALL_VIEWER_EXCEPT_HOST_HEADER,
        },
      },
      priceClass: cloudfront.PriceClass.PRICE_CLASS_200, // 日本を含む地域だけ（費用を抑える）
      webAclId: props.webAclArn, // ⑨ の WAF（us-east-1）を付ける（enableWaf が false なら付けない）
    });
    const siteUrl = `https://${distribution.distributionDomainName}/`;

    // ------------------------------------------------------------
    // ⑥ マネージドログイン（ドメイン）とアプリクライアント（認可コード + PKCE）
    // ------------------------------------------------------------
    const domain = userPool.addDomain('Domain', {
      cognitoDomain: { domainPrefix: props.cognitoDomainPrefix },
      managedLoginVersion: cognito.ManagedLoginVersion.NEWER_MANAGED_LOGIN,
    });

    // アプリクライアント。ブラウザで動く「公開クライアント」なので、シークレットは作らない
    const client = userPool.addClient('WebClient', {
      userPoolClientName: `${project}-web`,
      generateSecret: false,
      authFlows: { userSrp: true },
      oAuth: {
        flows: { authorizationCodeGrant: true }, // 認可コードフロー（PKCE は画面の JS が付ける）。implicit は使わない
        scopes: [cognito.OAuthScope.OPENID, cognito.OAuthScope.EMAIL, cognito.OAuthScope.PROFILE],
        callbackUrls: [siteUrl],
        logoutUrls: [siteUrl],
      },
      supportedIdentityProviders: [cognito.UserPoolClientIdentityProvider.COGNITO],
      preventUserExistenceErrors: true,
      accessTokenValidity: Duration.minutes(30),
      idTokenValidity: Duration.minutes(30),
      refreshTokenValidity: Duration.days(1),
      refreshTokenRotationGracePeriod: Duration.seconds(10), // リフレッシュトークンのローテーションを有効にする
      enableTokenRevocation: true,
    });

    // マネージドログインの見た目（Cognito の既定のスタイル）。アプリクライアントごとに必要
    const branding = new cognito.CfnManagedLoginBranding(this, 'ManagedLoginBranding', {
      userPoolId: userPool.userPoolId,
      clientId: client.userPoolClientId,
      useCognitoProvidedValues: true,
    });
    branding.node.addDependency(domain);

    // ------------------------------------------------------------
    // ⑦ API Gateway（HTTP API）の JWT オーソライザーとルート
    // ------------------------------------------------------------
    // 署名・発行者（iss）・対象のクライアント（aud / client_id）・有効期限を API Gateway が確かめる
    const authorizer = new HttpUserPoolAuthorizer('CognitoAuthorizer', userPool, {
      userPoolClients: [client],
      authorizerName: `${project}-jwt`,
    });
    const integration = new HttpLambdaIntegration('ApiIntegration', apiFn);

    const routes: Array<[apigwv2.HttpMethod, string]> = [
      [apigwv2.HttpMethod.GET, '/api/me'],
      [apigwv2.HttpMethod.GET, '/api/boards'],
      [apigwv2.HttpMethod.POST, '/api/boards'],
      [apigwv2.HttpMethod.GET, '/api/boards/{boardId}'],
      [apigwv2.HttpMethod.POST, '/api/boards/{boardId}/members'],
      [apigwv2.HttpMethod.DELETE, '/api/boards/{boardId}/members/{userId}'],
      [apigwv2.HttpMethod.GET, '/api/boards/{boardId}/posts'],
      [apigwv2.HttpMethod.POST, '/api/boards/{boardId}/posts'],
      [apigwv2.HttpMethod.PUT, '/api/boards/{boardId}/posts/{postId}'],
      [apigwv2.HttpMethod.DELETE, '/api/boards/{boardId}/posts/{postId}'],
      [apigwv2.HttpMethod.GET, '/api/boards/{boardId}/posts/{postId}/comments'],
      [apigwv2.HttpMethod.POST, '/api/boards/{boardId}/posts/{postId}/comments'],
      [apigwv2.HttpMethod.GET, '/api/boards/{boardId}/tasks'],
      [apigwv2.HttpMethod.POST, '/api/boards/{boardId}/tasks'],
      [apigwv2.HttpMethod.PUT, '/api/boards/{boardId}/tasks/{taskId}'],
      [apigwv2.HttpMethod.GET, '/api/my/tasks'],
      [apigwv2.HttpMethod.GET, '/api/admin/boards'],
    ];
    for (const [method, routePath] of routes) {
      httpApi.addRoutes({ path: routePath, methods: [method], integration, authorizer });
    }
    // 動作確認用（認証なし）。WAF のレート制限の実験にも使う
    httpApi.addRoutes({ path: '/api/health', methods: [apigwv2.HttpMethod.GET], integration });

    // ------------------------------------------------------------
    // ⑧ 画面のファイルと設定（config.json）を S3 に置く
    // ------------------------------------------------------------
    new s3deploy.BucketDeployment(this, 'DeploySite', {
      destinationBucket: siteBucket,
      sources: [
        s3deploy.Source.asset(webDir),
        // 画面が読む設定値。デプロイのたびに CDK が書き込むので、手で貼り付けなくてよい
        s3deploy.Source.jsonData('config.json', {
          region: this.region,
          userPoolId: userPool.userPoolId,
          clientId: client.userPoolClientId,
          cognitoDomain: cognitoDomainUrl,
          redirectUri: siteUrl,
          apiBase: '/api',
        }),
      ],
      distribution, // アップロードしたら CloudFront のキャッシュを消す
      distributionPaths: ['/*'],
      memoryLimit: 256,
    });

    // ------------------------------------------------------------
    // ⑩ 出力（次の章で使う値）
    // ------------------------------------------------------------
    new CfnOutput(this, 'SiteUrl', { value: siteUrl });
    new CfnOutput(this, 'ApiDirectUrl', { value: stage.url });
    new CfnOutput(this, 'UserPoolId', { value: userPool.userPoolId });
    new CfnOutput(this, 'UserPoolClientId', { value: client.userPoolClientId });
    new CfnOutput(this, 'CognitoDomain', { value: cognitoDomainUrl });
    new CfnOutput(this, 'TableName', { value: table.tableName });
    new CfnOutput(this, 'DistributionId', { value: distribution.distributionId });
  }
}
