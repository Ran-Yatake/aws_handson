import * as path from 'path';
import { CfnOutput, Duration, RemovalPolicy, Stack, StackProps, Tags } from 'aws-cdk-lib';
import { Construct } from 'constructs';
import * as acm from 'aws-cdk-lib/aws-certificatemanager';
import * as cloudfront from 'aws-cdk-lib/aws-cloudfront';
import * as origins from 'aws-cdk-lib/aws-cloudfront-origins';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as s3 from 'aws-cdk-lib/aws-s3';
import * as s3deploy from 'aws-cdk-lib/aws-s3-deployment';

export interface S3CloudFrontSiteStackProps extends StackProps {
  /** CloudFront の価格クラス（PriceClass_100 / PriceClass_200 / PriceClass_All） */
  readonly priceClass: string;
  /** HTML のキャッシュの既定の TTL（秒）。オリジンが Cache-Control を返さないときに使われる */
  readonly htmlDefaultTtlSeconds: number;
  /** （任意）独自ドメイン（例: gallery.example.com）。空なら使わない */
  readonly customDomainName: string;
  /** （任意）us-east-1 の ACM 証明書の ARN。空なら使わない */
  readonly certificateArn: string;
}

export class S3CloudFrontSiteStack extends Stack {
  constructor(scope: Construct, id: string, props: S3CloudFrontSiteStackProps) {
    super(scope, id, props);

    // ------------------------------------------------------------
    // ① 共通の設定：名前とタグ
    // ------------------------------------------------------------
    const project = 's3-cloudfront-site';
    Tags.of(this).add('Project', project);
    const rootDir = path.join(__dirname, '..', '..');

    // ------------------------------------------------------------
    // ② S3 バケット：非公開のまま（パブリックアクセスをすべてブロック）
    // ------------------------------------------------------------
    // ★ バケット名は世界で 1 つ。アカウント ID を入れて重ならないようにする
    const siteBucket = new s3.Bucket(this, 'SiteBucket', {
      bucketName: `${project}-cdk-${this.account}`,
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL, // ★ 公開しない。CloudFront（OAC）からだけ読ませる
      objectOwnership: s3.ObjectOwnership.BUCKET_OWNER_ENFORCED, // ACL を使わない
      encryption: s3.BucketEncryption.S3_MANAGED, // SSE-S3（追加料金なし）
      enforceSSL: true, // HTTPS 以外のアクセスを拒否するバケットポリシー
      // ③ バージョニング：誤って上書き・削除しても、前の版に戻せる
      versioned: true,
      // ④ ライフサイクルルール：古い版や途中で止まったアップロードを自動で片付ける
      lifecycleRules: [
        {
          id: 'expire-noncurrent-versions',
          noncurrentVersionExpiration: Duration.days(30), // 古い版は 30 日で削除
          noncurrentVersionsToRetain: 3, // ただし新しい方から 3 つは残す
          abortIncompleteMultipartUploadAfter: Duration.days(7),
        },
        {
          id: 'archive-to-standard-ia',
          prefix: 'archive/', // 過去の作品展のフォルダだけ
          transitions: [
            { storageClass: s3.StorageClass.INFREQUENT_ACCESS, transitionAfter: Duration.days(30) },
          ],
        },
      ],
      // 学習用：cdk destroy で中身（古い版も含む）ごと消す
      removalPolicy: RemovalPolicy.DESTROY,
      autoDeleteObjects: true,
    });

    // ------------------------------------------------------------
    // ⑤ CloudFront Functions：古い URL のリダイレクトと index.html の補完（viewer request）
    // ------------------------------------------------------------
    const viewerRequestFn = new cloudfront.Function(this, 'ViewerRequestFunction', {
      functionName: `${project}-viewer-request`,
      runtime: cloudfront.FunctionRuntime.JS_2_0,
      code: cloudfront.FunctionCode.fromFile({ filePath: path.join(rootDir, 'edge', 'viewer-request.js') }),
      comment: 'Redirect old URLs and append index.html to directory paths',
    });

    // ------------------------------------------------------------
    // ⑥ レスポンスヘッダーポリシー：セキュリティヘッダーを付ける
    // ------------------------------------------------------------
    const securityHeaders = new cloudfront.ResponseHeadersPolicy(this, 'SecurityHeadersPolicy', {
      responseHeadersPolicyName: `${project}-security-headers`,
      comment: 'Security headers for the Hidamari photo club site',
      securityHeadersBehavior: {
        strictTransportSecurity: { accessControlMaxAge: Duration.days(365), includeSubdomains: false, override: true },
        contentTypeOptions: { override: true }, // X-Content-Type-Options: nosniff
        frameOptions: { frameOption: cloudfront.HeadersFrameOption.DENY, override: true },
        referrerPolicy: { referrerPolicy: cloudfront.HeadersReferrerPolicy.STRICT_ORIGIN_WHEN_CROSS_ORIGIN, override: true },
        contentSecurityPolicy: {
          contentSecurityPolicy: "default-src 'self'; img-src 'self' data:; style-src 'self'; frame-ancestors 'none'",
          override: true,
        },
      },
      customHeadersBehavior: {
        customHeaders: [{ header: 'x-site-name', value: 'hidamari-photo-club', override: true }],
      },
      removeHeaders: ['server'], // オリジン（S3）の Server ヘッダーを消す
    });

    // ------------------------------------------------------------
    // ⑦ キャッシュポリシー：HTML は短め（既定 5 分）。assets は管理ポリシー CachingOptimized
    // ------------------------------------------------------------
    const htmlCachePolicy = new cloudfront.CachePolicy(this, 'HtmlCachePolicy', {
      cachePolicyName: `${project}-html`,
      comment: 'Short TTL for HTML pages',
      minTtl: Duration.seconds(0),
      defaultTtl: Duration.seconds(props.htmlDefaultTtlSeconds),
      maxTtl: Duration.days(1),
      cookieBehavior: cloudfront.CacheCookieBehavior.none(), // Cookie・クエリ文字列・ヘッダーはキャッシュキーに入れない
      queryStringBehavior: cloudfront.CacheQueryStringBehavior.none(),
      headerBehavior: cloudfront.CacheHeaderBehavior.none(),
      enableAcceptEncodingGzip: true,
      enableAcceptEncodingBrotli: true,
    });

    // ------------------------------------------------------------
    // ⑧ CloudFront ディストリビューション：OAC で非公開バケットから配信
    // ------------------------------------------------------------
    // ★ withOriginAccessControl は OAC を作り、バケットポリシーに
    //   「このディストリビューションからの s3:GetObject だけを許可」を自動で追加する
    const s3Origin = origins.S3BucketOrigin.withOriginAccessControl(siteBucket);

    const useCustomDomain = props.customDomainName !== '' && props.certificateArn !== '';

    const distribution = new cloudfront.Distribution(this, 'Distribution', {
      comment: `${project} (Hidamari photo club gallery)`,
      defaultRootObject: 'index.html', // https://xxx.cloudfront.net/ で index.html を返す
      defaultBehavior: {
        origin: s3Origin,
        viewerProtocolPolicy: cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS, // http → https
        allowedMethods: cloudfront.AllowedMethods.ALLOW_GET_HEAD,
        cachePolicy: htmlCachePolicy,
        responseHeadersPolicy: securityHeaders,
        compress: true,
        functionAssociations: [
          { function: viewerRequestFn, eventType: cloudfront.FunctionEventType.VIEWER_REQUEST },
        ],
      },
      additionalBehaviors: {
        // ファイル名にバージョンを入れた CSS・画像は長くキャッシュする
        '/assets/*': {
          origin: s3Origin,
          viewerProtocolPolicy: cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
          allowedMethods: cloudfront.AllowedMethods.ALLOW_GET_HEAD,
          cachePolicy: cloudfront.CachePolicy.CACHING_OPTIMIZED,
          responseHeadersPolicy: securityHeaders,
          compress: true,
        },
      },
      // ⑨ カスタムエラーページ：OAC では「無いファイル」が 403 で返るので、403 も 404.html にする
      errorResponses: [
        { httpStatus: 403, responseHttpStatus: 404, responsePagePath: '/404.html', ttl: Duration.seconds(10) },
        { httpStatus: 404, responseHttpStatus: 404, responsePagePath: '/404.html', ttl: Duration.seconds(10) },
      ],
      priceClass: props.priceClass as cloudfront.PriceClass,
      httpVersion: cloudfront.HttpVersion.HTTP2_AND_3,
      // ⑩ （任意）独自ドメイン：証明書は us-east-1 の ACM のものしか使えない
      ...(useCustomDomain
        ? {
            domainNames: [props.customDomainName],
            certificate: acm.Certificate.fromCertificateArn(this, 'Certificate', props.certificateArn),
            minimumProtocolVersion: cloudfront.SecurityPolicyProtocol.TLS_V1_2_2021,
          }
        : {}),
    });

    // ------------------------------------------------------------
    // ⑪ サイトのファイルをアップロード（BucketDeployment）
    // ------------------------------------------------------------
    // BucketDeployment は裏で Lambda（AWS CLI 入り）を動かして、site/ を S3 に同期する
    const deployLogGroup = new logs.LogGroup(this, 'DeployLogGroup', {
      logGroupName: `/aws/lambda/${project}-deploy`,
      retention: logs.RetentionDays.ONE_WEEK,
      removalPolicy: RemovalPolicy.DESTROY,
    });

    // (a) HTML など：Cache-Control は 5 分。更新したらディストリビューションを無効化（/*）
    new s3deploy.BucketDeployment(this, 'DeployPages', {
      sources: [s3deploy.Source.asset(path.join(rootDir, 'site'), { exclude: ['assets/**'] })],
      destinationBucket: siteBucket,
      exclude: ['assets/*'], // assets/ は (b) が担当（ここでは消さない）
      cacheControl: [s3deploy.CacheControl.setPublic(), s3deploy.CacheControl.maxAge(Duration.minutes(5))],
      distribution,
      distributionPaths: ['/*'], // 無効化のパス（/* は「1 パス」として数えられる）
      logGroup: deployLogGroup,
    });

    // (b) assets/（CSS・画像）：ファイル名にバージョンを入れる前提で 1 年キャッシュ
    new s3deploy.BucketDeployment(this, 'DeployAssets', {
      sources: [s3deploy.Source.asset(path.join(rootDir, 'site', 'assets'))],
      destinationBucket: siteBucket,
      destinationKeyPrefix: 'assets/',
      cacheControl: [
        s3deploy.CacheControl.setPublic(),
        s3deploy.CacheControl.maxAge(Duration.days(365)),
        s3deploy.CacheControl.immutable(),
      ],
      logGroup: deployLogGroup,
    });

    // ------------------------------------------------------------
    // ⑫ 出力
    // ------------------------------------------------------------
    new CfnOutput(this, 'BucketName', { value: siteBucket.bucketName });
    new CfnOutput(this, 'DistributionId', { value: distribution.distributionId });
    new CfnOutput(this, 'DistributionDomainName', { value: distribution.distributionDomainName });
    new CfnOutput(this, 'SiteUrl', {
      value: useCustomDomain ? `https://${props.customDomainName}/` : `https://${distribution.distributionDomainName}/`,
    });
  }
}
