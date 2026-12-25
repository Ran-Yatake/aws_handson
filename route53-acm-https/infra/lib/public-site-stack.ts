import * as path from 'path';
import { CfnOutput, Duration, RemovalPolicy, Stack, StackProps, Tags } from 'aws-cdk-lib';
import { Construct } from 'constructs';
import * as acm from 'aws-cdk-lib/aws-certificatemanager';
import * as cloudfront from 'aws-cdk-lib/aws-cloudfront';
import * as origins from 'aws-cdk-lib/aws-cloudfront-origins';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as route53 from 'aws-cdk-lib/aws-route53';
import * as targets from 'aws-cdk-lib/aws-route53-targets';
import * as s3 from 'aws-cdk-lib/aws-s3';
import * as s3deploy from 'aws-cdk-lib/aws-s3-deployment';

export interface PublicSiteStackProps extends StackProps {
  /** 公開ホストゾーンの名前（例: example.com） */
  readonly domainName: string;
  /** 公開ホストゾーンの ID（例: Z0123456789EXAMPLE） */
  readonly hostedZoneId: string;
  /** サイトのホスト名（例: camp → camp.example.com）。"@" ならゾーンの頂点 */
  readonly siteHost: string;
}

/** B コース：自分のドメインで HTTPS のサイトを公開する（us-east-1 に作る） */
export class PublicSiteStack extends Stack {
  constructor(scope: Construct, id: string, props: PublicSiteStackProps) {
    super(scope, id, props);

    const project = 'route53-acm-https';
    Tags.of(this).add('Project', project);
    const siteName = props.siteHost === '@' || props.siteHost === '' ? props.domainName : `${props.siteHost}.${props.domainName}`;

    // ------------------------------------------------------------
    // ⑬ 公開ホストゾーン：すでにあるものを ID と名前で参照する（作らない・消さない）
    // ------------------------------------------------------------
    // ★ fromLookup は AWS に問い合わせて cdk.context.json を作るので使わない
    const zone = route53.HostedZone.fromHostedZoneAttributes(this, 'Zone', {
      zoneName: props.domainName,
      hostedZoneId: props.hostedZoneId,
    });

    // ------------------------------------------------------------
    // ⑭ ACM の証明書：DNS 検証。検証用の CNAME もホストゾーンに自動で登録される
    // ------------------------------------------------------------
    const certificate = new acm.Certificate(this, 'Certificate', {
      domainName: siteName,
      validation: acm.CertificateValidation.fromDns(zone),
      certificateName: `${project}-cert`,
    });

    // ------------------------------------------------------------
    // ⑮ S3 バケット：非公開のまま
    // ------------------------------------------------------------
    const bucket = new s3.Bucket(this, 'SiteBucket', {
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      encryption: s3.BucketEncryption.S3_MANAGED,
      enforceSSL: true,
      removalPolicy: RemovalPolicy.DESTROY, // 学習用：destroy で中身ごと消す
      autoDeleteObjects: true,
    });

    // ------------------------------------------------------------
    // ⑯ CloudFront：代替ドメイン名と証明書を付け、HTTP は HTTPS へリダイレクト
    // ------------------------------------------------------------
    const distribution = new cloudfront.Distribution(this, 'Distribution', {
      comment: `${project} (Yamabiko campsite)`,
      defaultRootObject: 'index.html',
      domainNames: [siteName],
      certificate, // ★ us-east-1 の証明書しか使えない
      minimumProtocolVersion: cloudfront.SecurityPolicyProtocol.TLS_V1_2_2021,
      priceClass: cloudfront.PriceClass.PRICE_CLASS_200,
      defaultBehavior: {
        origin: origins.S3BucketOrigin.withOriginAccessControl(bucket),
        viewerProtocolPolicy: cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
        cachePolicy: cloudfront.CachePolicy.CACHING_OPTIMIZED,
      },
    });

    // ------------------------------------------------------------
    // ⑰ エイリアスレコード：A（IPv4）と AAAA（IPv6）
    // ------------------------------------------------------------
    const target = route53.RecordTarget.fromAlias(new targets.CloudFrontTarget(distribution));
    new route53.ARecord(this, 'SiteA', { zone, recordName: `${siteName}.`, target });
    new route53.AaaaRecord(this, 'SiteAaaa', { zone, recordName: `${siteName}.`, target });

    // ------------------------------------------------------------
    // ⑱ サイトのファイルをアップロードして、出力を表示する
    // ------------------------------------------------------------
    const deployLogs = new logs.LogGroup(this, 'DeployLogs', {
      logGroupName: `/aws/lambda/${project}-deploy`,
      retention: logs.RetentionDays.ONE_WEEK,
      removalPolicy: RemovalPolicy.DESTROY,
    });
    new s3deploy.BucketDeployment(this, 'DeploySite', {
      sources: [s3deploy.Source.asset(path.join(__dirname, '..', '..', 'site'))],
      destinationBucket: bucket,
      cacheControl: [s3deploy.CacheControl.setPublic(), s3deploy.CacheControl.maxAge(Duration.minutes(5))],
      distribution,
      distributionPaths: ['/*'],
      logGroup: deployLogs,
    });

    new CfnOutput(this, 'SiteUrl', { value: `https://${siteName}/` });
    new CfnOutput(this, 'DistributionDomainName', { value: distribution.distributionDomainName });
    new CfnOutput(this, 'CertificateArn', { value: certificate.certificateArn });
  }
}
