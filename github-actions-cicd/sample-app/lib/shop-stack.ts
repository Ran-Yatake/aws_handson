import * as path from 'path';
import { CfnOutput, DefaultStackSynthesizer, Duration, RemovalPolicy, Stack, StackProps, Tags } from 'aws-cdk-lib';
import { Construct } from 'constructs';
import * as cloudfront from 'aws-cdk-lib/aws-cloudfront';
import * as origins from 'aws-cdk-lib/aws-cloudfront-origins';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as s3 from 'aws-cdk-lib/aws-s3';
import * as s3deploy from 'aws-cdk-lib/aws-s3-deployment';

export interface ShopStackProps extends StackProps {
  /** 環境の名前 */
  readonly envName: 'staging' | 'production';
  /** この環境が使う、CDK のブートストラップの目印 */
  readonly qualifier: string;
  /** 版の番号（コミットの ID） */
  readonly version: string;
}

export class ShopStack extends Stack {
  constructor(scope: Construct, id: string, props: ShopStackProps) {
    // ① 環境ごとに、別のブートストラップ（＝別のロールとバケット）を使う
    super(scope, id, {
      ...props,
      synthesizer: new DefaultStackSynthesizer({ qualifier: props.qualifier }),
    });

    const isProduction = props.envName === 'production';
    const prefix = `kujira-shop-${props.envName}`;
    const root = path.join(__dirname, '..');
    Tags.of(this).add('Project', 'github-actions-cicd');
    Tags.of(this).add('Environment', props.envName);

    // ② サイトのファイルを置くバケット（公開しない。CloudFront からだけ読める）
    const siteBucket = new s3.Bucket(this, 'SiteBucket', {
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      encryption: s3.BucketEncryption.S3_MANAGED,
      enforceSSL: true,
      // 学習用：cdk destroy で中身ごと消す（中身は、いつでもコードから作り直せる）
      removalPolicy: RemovalPolicy.DESTROY,
      autoDeleteObjects: true,
    });

    // ③ API の Lambda 関数。版の番号と環境の名前は、環境変数で渡す
    const menuLogGroup = new logs.LogGroup(this, 'MenuLogGroup', {
      logGroupName: `/aws/lambda/${prefix}-menu`,
      retention: logs.RetentionDays.ONE_WEEK,
      removalPolicy: RemovalPolicy.DESTROY,
    });
    const menuFn = new lambda.Function(this, 'MenuFunction', {
      functionName: `${prefix}-menu`,
      runtime: lambda.Runtime.NODEJS_24_X,
      architecture: lambda.Architecture.ARM_64,
      handler: 'index.handler',
      code: lambda.Code.fromAsset(path.join(root, 'lambda', 'menu')),
      memorySize: 256,
      timeout: Duration.seconds(5),
      logGroup: menuLogGroup,
      environment: {
        APP_ENV: props.envName,
        APP_VERSION: props.version,
      },
    });

    // ④ 関数 URL。AWS_IAM にして、CloudFront（OAC の署名つき）からだけ呼べるようにする
    const menuUrl = menuFn.addFunctionUrl({ authType: lambda.FunctionUrlAuthType.AWS_IAM });

    // ⑤ レスポンスに付けるヘッダー。検証環境は、検索サイトに載らないようにする
    const headers = new cloudfront.ResponseHeadersPolicy(this, 'Headers', {
      responseHeadersPolicyName: `${prefix}-headers`,
      securityHeadersBehavior: {
        contentTypeOptions: { override: true },
        frameOptions: { frameOption: cloudfront.HeadersFrameOption.DENY, override: true },
        referrerPolicy: {
          referrerPolicy: cloudfront.HeadersReferrerPolicy.STRICT_ORIGIN_WHEN_CROSS_ORIGIN,
          override: true,
        },
        strictTransportSecurity: { accessControlMaxAge: Duration.days(365), override: true },
        contentSecurityPolicy: { contentSecurityPolicy: "default-src 'self'; frame-ancestors 'none'", override: true },
      },
      customHeadersBehavior: isProduction
        ? undefined
        : { customHeaders: [{ header: 'X-Robots-Tag', value: 'noindex, nofollow', override: true }] },
    });

    // ⑥ CloudFront。/api/* は Lambda へ、それ以外は S3 へ
    const distribution = new cloudfront.Distribution(this, 'Cdn', {
      comment: `${prefix} (github-actions-cicd)`,
      defaultRootObject: 'index.html',
      priceClass: cloudfront.PriceClass.PRICE_CLASS_200,
      httpVersion: cloudfront.HttpVersion.HTTP2_AND_3,
      defaultBehavior: {
        origin: origins.S3BucketOrigin.withOriginAccessControl(siteBucket),
        viewerProtocolPolicy: cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
        cachePolicy: cloudfront.CachePolicy.CACHING_OPTIMIZED,
        responseHeadersPolicy: headers,
      },
      additionalBehaviors: {
        '/api/*': {
          origin: origins.FunctionUrlOrigin.withOriginAccessControl(menuUrl),
          viewerProtocolPolicy: cloudfront.ViewerProtocolPolicy.HTTPS_ONLY,
          allowedMethods: cloudfront.AllowedMethods.ALLOW_GET_HEAD,
          cachePolicy: cloudfront.CachePolicy.CACHING_DISABLED,
          originRequestPolicy: cloudfront.OriginRequestPolicy.ALL_VIEWER_EXCEPT_HOST_HEADER,
          responseHeadersPolicy: headers,
        },
      },
    });

    // ⑦ サイトのファイルと version.json を S3 に置き、CloudFront のキャッシュを消す
    new s3deploy.BucketDeployment(this, 'DeploySite', {
      destinationBucket: siteBucket,
      sources: [
        s3deploy.Source.asset(path.join(root, 'site')),
        s3deploy.Source.jsonData('version.json', { version: props.version }),
      ],
      distribution,
      distributionPaths: ['/*'],
      logGroup: new logs.LogGroup(this, 'DeploySiteLogGroup', {
        logGroupName: `/aws/lambda/${prefix}-deploy-site`,
        retention: logs.RetentionDays.ONE_WEEK,
        removalPolicy: RemovalPolicy.DESTROY,
      }),
    });

    // ⑧ 出力。ワークフローが SiteUrl を読んで、動作の確認に使う
    new CfnOutput(this, 'SiteUrl', { value: `https://${distribution.distributionDomainName}` });
    new CfnOutput(this, 'MenuFunctionName', { value: menuFn.functionName });
  }
}
