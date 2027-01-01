// 06 まつぼっくり弁当：厨房の伝票の印刷
import { CfnOutput, Duration, RemovalPolicy, Stack } from 'aws-cdk-lib';
import * as sqs from 'aws-cdk-lib/aws-sqs';
import { pythonFunction, ScenarioFactory } from '../common';

export const scenario06: ScenarioFactory = (scope, id, settings, props) => {
  const stack = new Stack(scope, id, props);
  const queue = new sqs.Queue(stack, 'SlipQueue', {
    queueName: 'nagisa-s06-slips',
    visibilityTimeout: Duration.seconds(settings.s06.visibilityTimeoutSeconds),
    retentionPeriod: Duration.minutes(5),
    enforceSSL: true,
    removalPolicy: RemovalPolicy.DESTROY,
  });
  const fn = pythonFunction(stack, 'Kitchen', 'nagisa-s06-kitchen', 'kitchen', {
    timeout: Duration.seconds(60),
    environment: { QUEUE_URL: queue.queueUrl },
  });
  queue.grantSendMessages(fn);
  queue.grantConsumeMessages(fn);
  new CfnOutput(stack, 'FunctionName', { value: fn.functionName });
  new CfnOutput(stack, 'QueueName', { value: queue.queueName });
  return stack;
};
