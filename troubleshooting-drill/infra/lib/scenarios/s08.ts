// 08 潮騒資料館：VPC の中の集計係
import * as path from 'path';
import { CfnOutput, Duration, Stack } from 'aws-cdk-lib';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as s3deploy from 'aws-cdk-lib/aws-s3-deployment';
import { logGroup, privateBucket, pythonFunction, ROOT, ScenarioFactory } from '../common';

export const scenario08: ScenarioFactory = (scope, id, settings, props) => {
  const stack = new Stack(scope, id, props);
  const vpc = new ec2.Vpc(stack, 'Vpc', {
    vpcName: 'nagisa-s08-vpc',
    ipAddresses: ec2.IpAddresses.cidr('10.8.0.0/16'),
    maxAzs: 2,
    natGateways: 0,
    subnetConfiguration: [{ name: 'private', subnetType: ec2.SubnetType.PRIVATE_ISOLATED, cidrMask: 24 }],
  });
  const bucket = privateBucket(stack, 'RecordsBucket');
  new s3deploy.BucketDeployment(stack, 'Records', {
    destinationBucket: bucket,
    sources: [s3deploy.Source.asset(path.join(ROOT, 'site/s08'))],
    logGroup: logGroup(stack, 'RecordsLogs'),
  });

  new ec2.CfnVPCEndpoint(stack, 'S3Endpoint', {
    vpcId: vpc.vpcId,
    vpcEndpointType: 'Gateway',
    serviceName: `com.amazonaws.${stack.region}.s3`,
    routeTableIds: settings.s08.endpointSubnets.map((i) => vpc.isolatedSubnets[i].routeTable.routeTableId),
    policyDocument: new iam.PolicyDocument({
      statements: [
        new iam.PolicyStatement({
          principals: [new iam.AnyPrincipal()],
          actions: ['s3:GetObject'],
          resources: [bucket.arnForObjects(settings.s08.endpointObjects)],
        }),
      ],
    }),
    tags: [{ key: 'Name', value: 'nagisa-s08-s3' }],
  });

  const sg = new ec2.SecurityGroup(stack, 'ReportSecurityGroup', {
    vpc,
    securityGroupName: 'nagisa-s08-report-sg',
    description: 'Shiosai Museum report function',
  });
  const fn = pythonFunction(stack, 'Report', 'nagisa-s08-report', 'report', {
    vpc,
    vpcSubnets: { subnets: [vpc.isolatedSubnets[1]] },
    securityGroups: [sg],
    timeout: Duration.seconds(30),
    environment: { BUCKET_NAME: bucket.bucketName },
  });
  fn.addToRolePolicy(
    new iam.PolicyStatement({ actions: ['s3:GetObject'], resources: [bucket.arnForObjects('*')] }),
  );
  new CfnOutput(stack, 'FunctionName', { value: fn.functionName });
  new CfnOutput(stack, 'BucketName', { value: bucket.bucketName });
  return stack;
};
