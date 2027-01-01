// 02 しおかぜ写真館：S3 と CloudFront のサイト
import * as path from 'path';
import { CfnOutput, Stack } from 'aws-cdk-lib';
import * as cloudfront from 'aws-cdk-lib/aws-cloudfront';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as s3deploy from 'aws-cdk-lib/aws-s3-deployment';
import { logGroup, privateBucket, ROOT, ScenarioFactory } from '../common';

export const scenario02: ScenarioFactory = (scope, id, settings, props) => {
  const stack = new Stack(scope, id, props);
  const bucket = privateBucket(stack, 'SiteBucket');

  const oac = new cloudfront.CfnOriginAccessControl(stack, 'Oac', {
    originAccessControlConfig: {
      name: 'nagisa-s02-oac',
      originAccessControlOriginType: 's3',
      signingBehavior: 'always',
      signingProtocol: 'sigv4',
    },
  });
  const distribution = new cloudfront.CfnDistribution(stack, 'Distribution', {
    distributionConfig: {
      enabled: true,
      comment: 'nagisa-s02-site',
      defaultRootObject: settings.s02.rootObject,
      httpVersion: 'http2',
      priceClass: 'PriceClass_200',
      origins: [
        {
          id: 'site',
          domainName: bucket.bucketRegionalDomainName,
          originAccessControlId: oac.attrId,
          s3OriginConfig: { originAccessIdentity: '' },
        },
      ],
      defaultCacheBehavior: {
        targetOriginId: 'site',
        viewerProtocolPolicy: 'redirect-to-https',
        compress: true,
        cachePolicyId: cloudfront.CachePolicy.CACHING_OPTIMIZED.cachePolicyId,
      },
    },
  });
  bucket.addToResourcePolicy(
    new iam.PolicyStatement({
      sid: 'AllowCloudFront',
      principals: [new iam.ServicePrincipal('cloudfront.amazonaws.com')],
      actions: ['s3:GetObject'],
      resources: settings.s02.readablePaths.map((p) => bucket.arnForObjects(p)),
      conditions: {
        StringEquals: {
          'AWS:SourceArn': stack.formatArn({
            service: 'cloudfront',
            region: '',
            resource: 'distribution',
            resourceName: distribution.attrId,
          }),
        },
      },
    }),
  );
  new s3deploy.BucketDeployment(stack, 'SiteFiles', {
    destinationBucket: bucket,
    sources: [s3deploy.Source.asset(path.join(ROOT, 'site/s02'))],
    logGroup: logGroup(stack, 'SiteFilesLogs'),
  });

  new CfnOutput(stack, 'SiteUrl', { value: `https://${distribution.attrDomainName}/` });
  new CfnOutput(stack, 'BucketName', { value: bucket.bucketName });
  return stack;
};
