// 07 あおぞら体操クラブ：体験教室の申し込み
import { CfnOutput, Stack } from 'aws-cdk-lib';
import { httpApi, pythonFunction, ScenarioFactory } from '../common';

export const scenario07: ScenarioFactory = (scope, id, settings, props) => {
  const stack = new Stack(scope, id, props);
  const fn = pythonFunction(stack, 'Lessons', 'nagisa-s07-lessons', 'lessons');
  const url = httpApi(
    stack,
    'nagisa-s07-api',
    [
      { id: 'List', key: 'GET /lessons', fn },
      { id: 'Entry', key: 'POST /entries', fn },
    ],
    {
      allowOrigins: ['http://localhost:8000'],
      allowMethods: ['GET', 'POST'],
      allowHeaders: settings.s07.allowHeaders,
    },
  );
  new CfnOutput(stack, 'ApiUrl', { value: url });
  return stack;
};
