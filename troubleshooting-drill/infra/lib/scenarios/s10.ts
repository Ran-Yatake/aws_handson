// 10 ゆきうさぎアイス：冷凍庫の温度の見張り
import { CfnOutput, Duration, Stack } from 'aws-cdk-lib';
import * as cloudwatch from 'aws-cdk-lib/aws-cloudwatch';
import * as actions from 'aws-cdk-lib/aws-cloudwatch-actions';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as sns from 'aws-cdk-lib/aws-sns';
import { pythonFunction, ScenarioFactory } from '../common';

const NAMESPACE = 'Nagisa/Drill10';

export const scenario10: ScenarioFactory = (scope, id, settings, props) => {
  const stack = new Stack(scope, id, props);
  const fn = pythonFunction(stack, 'Sensor', 'nagisa-s10-sensor', 'sensor', {
    environment: { NAMESPACE, SHOP: 'ekimae', FREEZER: 'f-01' },
  });
  fn.addToRolePolicy(
    new iam.PolicyStatement({
      actions: ['cloudwatch:PutMetricData'],
      resources: ['*'],
      conditions: { StringEquals: { 'cloudwatch:namespace': NAMESPACE } },
    }),
  );
  const topic = new sns.Topic(stack, 'Topic', { topicName: 'nagisa-s10-alerts' });
  const alarm = new cloudwatch.Alarm(stack, 'FreezerAlarm', {
    alarmName: 'nagisa-s10-freezer',
    alarmDescription: 'Freezer temperature is above -15',
    metric: new cloudwatch.Metric({
      namespace: NAMESPACE,
      metricName: 'Temperature',
      dimensionsMap: settings.s10.alarmDimensions,
      statistic: cloudwatch.Stats.MAXIMUM,
      period: Duration.minutes(1),
    }),
    comparisonOperator: cloudwatch.ComparisonOperator.GREATER_THAN_THRESHOLD,
    threshold: -15,
    evaluationPeriods: 1,
    treatMissingData: settings.s10.treatMissingData as cloudwatch.TreatMissingData,
  });
  alarm.addAlarmAction(new actions.SnsAction(topic));
  new CfnOutput(stack, 'FunctionName', { value: fn.functionName });
  new CfnOutput(stack, 'AlarmName', { value: alarm.alarmName });
  return stack;
};
