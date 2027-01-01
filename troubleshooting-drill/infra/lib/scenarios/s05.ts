// 05 とびうお便：送料の見積もり API
import { CfnOutput, Duration, Stack } from 'aws-cdk-lib';
import { httpApi, pythonFunction, ScenarioFactory } from '../common';

export const scenario05: ScenarioFactory = (scope, id, settings, props) => {
  const stack = new Stack(scope, id, props);
  const fn = pythonFunction(stack, 'Estimate', 'nagisa-s05-estimate', 'estimate', {
    memorySize: settings.s05.memorySize,
    timeout: Duration.seconds(settings.s05.timeoutSeconds),
  });
  const url = httpApi(stack, 'nagisa-s05-api', [{ id: 'Estimate', key: 'GET /estimate', fn }]);
  new CfnOutput(stack, 'ApiUrl', { value: url });
  return stack;
};
