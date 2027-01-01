// 総合問題 つばめ文具店：注文の受付と控え
import { CfnOutput, Duration, RemovalPolicy, Stack } from 'aws-cdk-lib';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as kms from 'aws-cdk-lib/aws-kms';
import { SqsEventSource } from 'aws-cdk-lib/aws-lambda-event-sources';
import * as s3 from 'aws-cdk-lib/aws-s3';
import * as sqs from 'aws-cdk-lib/aws-sqs';
import { httpApi, privateBucket, pythonFunction, ScenarioFactory } from '../common';

export const scenarioFinal: ScenarioFactory = (scope, id, settings, props) => {
  const stack = new Stack(scope, id, props);
  const s = settings.final;

  const key = new kms.Key(stack, 'ReceiptKey', { description: 'Tsubame receipts', removalPolicy: RemovalPolicy.DESTROY });
  key.addAlias('alias/nagisa-final-receipts');
  const bucket = privateBucket(stack, 'ReceiptBucket', { encryption: s3.BucketEncryption.KMS, encryptionKey: key });
  const dlq = new sqs.Queue(stack, 'OrderDlq', { queueName: 'nagisa-final-orders-dlq', enforceSSL: true });
  const queue = new sqs.Queue(stack, 'OrderQueue', {
    queueName: 'nagisa-final-orders',
    visibilityTimeout: Duration.seconds(60),
    enforceSSL: true,
    deadLetterQueue: { queue: dlq, maxReceiveCount: 5 },
  });

  // 受付：注文をキューに入れる
  const accept = pythonFunction(stack, 'Accept', 'nagisa-final-accept', 'final_accept', {
    environment: { QUEUE_URL: queue.queueUrl },
  });
  queue.grantSendMessages(accept);

  // 控え係：キューから取り出し、控えを S3 に置く
  const worker = pythonFunction(stack, 'Worker', 'nagisa-final-worker', 'final_worker', {
    environment: { BUCKET_NAME: bucket.bucketName },
  });
  worker.addEventSource(new SqsEventSource(queue, { batchSize: 1, enabled: s.workerEnabled }));
  worker.addToRolePolicy(
    new iam.PolicyStatement({ actions: ['s3:PutObject'], resources: [bucket.arnForObjects('receipts/*')] }),
  );
  worker.addToRolePolicy(new iam.PolicyStatement({ actions: s.keyActions, resources: [key.keyArn] }));

  // 照会：控えを読んで返す
  const status = pythonFunction(stack, 'Status', 'nagisa-final-status', 'final_status', {
    environment: { BUCKET_NAME: bucket.bucketName, READ_PREFIX: s.readPrefix },
  });
  status.addToRolePolicy(new iam.PolicyStatement({ actions: ['s3:ListBucket'], resources: [bucket.bucketArn] }));
  status.addToRolePolicy(new iam.PolicyStatement({ actions: ['s3:GetObject'], resources: [bucket.arnForObjects('*')] }));
  status.addToRolePolicy(new iam.PolicyStatement({ actions: ['kms:Decrypt'], resources: [key.keyArn] }));

  const url = httpApi(stack, 'nagisa-final-api', [
    { id: 'Accept', key: 'POST /orders', fn: accept, invokePath: s.invokePath },
    { id: 'Status', key: 'GET /orders/{id}', fn: status, invokePath: '/*/*/orders/*' },
  ]);
  new CfnOutput(stack, 'ApiUrl', { value: url });
  new CfnOutput(stack, 'BucketName', { value: bucket.bucketName });
  return stack;
};
