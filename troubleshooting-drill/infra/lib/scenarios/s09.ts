// 09 ひだまり町内会：暗号化した帳簿を読む
import * as path from 'path';
import { CfnOutput, RemovalPolicy, Stack } from 'aws-cdk-lib';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as kms from 'aws-cdk-lib/aws-kms';
import * as s3 from 'aws-cdk-lib/aws-s3';
import * as s3deploy from 'aws-cdk-lib/aws-s3-deployment';
import { logGroup, privateBucket, pythonFunction, ROOT, ScenarioFactory } from '../common';

export const scenario09: ScenarioFactory = (scope, id, settings, props) => {
  const stack = new Stack(scope, id, props);
  const key = new kms.Key(stack, 'LedgerKey', {
    description: 'Hidamari ledger',
    removalPolicy: RemovalPolicy.DESTROY,
  });
  const alias = key.addAlias('alias/nagisa-s09-ledger');
  const bucket = privateBucket(stack, 'LedgerBucket', { encryption: s3.BucketEncryption.KMS, encryptionKey: key });
  new s3deploy.BucketDeployment(stack, 'Ledger', {
    destinationBucket: bucket,
    sources: [s3deploy.Source.asset(path.join(ROOT, 'site/s09'))],
    logGroup: logGroup(stack, 'LedgerLogs'),
  });

  const boundary = new iam.ManagedPolicy(stack, 'Boundary', {
    managedPolicyName: 'nagisa-s09-boundary',
    statements: [
      new iam.PolicyStatement({ actions: ['logs:CreateLogStream', 'logs:PutLogEvents'], resources: ['*'] }),
      new iam.PolicyStatement({ actions: settings.s09.boundaryActions, resources: ['*'] }),
    ],
  });
  const role = new iam.Role(stack, 'ReaderRole', {
    roleName: 'nagisa-s09-reader-role',
    assumedBy: new iam.ServicePrincipal('lambda.amazonaws.com'),
    managedPolicies: [iam.ManagedPolicy.fromAwsManagedPolicyName('service-role/AWSLambdaBasicExecutionRole')],
    permissionsBoundary: boundary,
    inlinePolicies: {
      'read-ledger': new iam.PolicyDocument({
        statements: [
          new iam.PolicyStatement({ actions: ['s3:GetObject'], resources: [bucket.arnForObjects('*')] }),
          new iam.PolicyStatement({
            actions: ['kms:Decrypt'],
            resources: [settings.s09.decryptResource === 'key' ? key.keyArn : alias.aliasArn],
          }),
        ],
      }),
    },
  });
  const fn = pythonFunction(stack, 'Reader', 'nagisa-s09-reader', 'ledger', {
    role,
    environment: { BUCKET_NAME: bucket.bucketName },
  });
  new CfnOutput(stack, 'FunctionName', { value: fn.functionName });
  new CfnOutput(stack, 'BucketName', { value: bucket.bucketName });
  return stack;
};
