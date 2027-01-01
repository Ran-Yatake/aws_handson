// シナリオで共通に使う部品
import * as path from 'path';
import { Duration, Fn, RemovalPolicy, Stack, StackProps } from 'aws-cdk-lib';
import * as apigw from 'aws-cdk-lib/aws-apigatewayv2';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as s3 from 'aws-cdk-lib/aws-s3';
import { Construct } from 'constructs';
import { Settings } from './settings';

export type ScenarioFactory = (scope: Construct, id: string, settings: Settings, props: StackProps) => Stack;

export const ROOT = path.join(__dirname, '..', '..');

/** 1 週間で消えるロググループ */
export function logGroup(scope: Construct, id: string, name?: string): logs.LogGroup {
  return new logs.LogGroup(scope, id, {
    logGroupName: name,
    retention: logs.RetentionDays.ONE_WEEK,
    removalPolicy: RemovalPolicy.DESTROY,
  });
}

/** lambda/<folder> のコードで関数を作る */
export function pythonFunction(
  scope: Construct,
  id: string,
  name: string,
  folder: string,
  props: Partial<lambda.FunctionProps> = {},
): lambda.Function {
  return new lambda.Function(scope, id, {
    functionName: name,
    runtime: lambda.Runtime.PYTHON_3_12,
    architecture: lambda.Architecture.ARM_64,
    handler: 'app.handler',
    code: lambda.Code.fromAsset(path.join(ROOT, 'lambda', folder)),
    memorySize: 256,
    timeout: Duration.seconds(10),
    logGroup: logGroup(scope, `${id}Logs`, `/aws/lambda/${name}`),
    ...props,
  });
}

/** 公開しない、スタックと一緒に消えるバケット */
export function privateBucket(scope: Construct, id: string, props: s3.BucketProps = {}): s3.Bucket {
  return new s3.Bucket(scope, id, {
    blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
    objectOwnership: s3.ObjectOwnership.BUCKET_OWNER_ENFORCED,
    removalPolicy: RemovalPolicy.DESTROY,
    autoDeleteObjects: true,
    ...props,
  });
}

export interface Route {
  id: string;
  key: string; // 例: 'GET /estimate'
  fn: lambda.Function;
  invokePath?: string;
}

/** HTTP API（スロットリングとアクセスログつき）を作り、URL を返す */
export function httpApi(stack: Stack, name: string, routes: Route[], cors?: apigw.CfnApi.CorsProperty): string {
  const api = new apigw.CfnApi(stack, 'Api', { name, protocolType: 'HTTP', corsConfiguration: cors });
  for (const r of routes) {
    const integration = new apigw.CfnIntegration(stack, `${r.id}Integration`, {
      apiId: api.ref,
      integrationType: 'AWS_PROXY',
      integrationUri: r.fn.functionArn,
      payloadFormatVersion: '2.0',
    });
    new apigw.CfnRoute(stack, `${r.id}Route`, {
      apiId: api.ref,
      routeKey: r.key,
      target: `integrations/${integration.ref}`,
    });
    new lambda.CfnPermission(stack, `${r.id}Permission`, {
      action: 'lambda:InvokeFunction',
      functionName: r.fn.functionName,
      principal: 'apigateway.amazonaws.com',
      sourceArn: stack.formatArn({
        service: 'execute-api',
        resource: api.ref,
        resourceName: (r.invokePath ?? `/*/*${r.key.split(' ')[1]}`).slice(1),
      }),
    });
  }
  const access = logGroup(stack, 'AccessLogs', `/aws/apigateway/${name}`);
  new apigw.CfnStage(stack, 'Stage', {
    apiId: api.ref,
    stageName: '$default',
    autoDeploy: true,
    defaultRouteSettings: { throttlingRateLimit: 5, throttlingBurstLimit: 10 },
    accessLogSettings: {
      destinationArn: access.logGroupArn,
      format: JSON.stringify({
        time: '$context.requestTime',
        route: '$context.routeKey',
        method: '$context.httpMethod',
        path: '$context.path',
        status: '$context.status',
        integrationStatus: '$context.integrationStatus',
        integrationLatency: '$context.integrationLatency',
        error: '$context.error.message',
        integrationError: '$context.integrationErrorMessage',
      }),
    },
  });
  return api.attrApiEndpoint;
}

/** Session Manager で入れる EC2 用のインスタンスプロファイル */
export function ssmProfile(stack: Stack): iam.CfnInstanceProfile {
  const role = new iam.Role(stack, 'InstanceRole', {
    assumedBy: new iam.ServicePrincipal('ec2.amazonaws.com'),
    managedPolicies: [iam.ManagedPolicy.fromAwsManagedPolicyName('AmazonSSMManagedInstanceCore')],
  });
  return new iam.CfnInstanceProfile(stack, 'InstanceProfile', { roles: [role.roleName] });
}

/** Web サーバー（Amazon Linux 2023・t3.micro・IMDSv2 必須）。中身は site/<folder> のファイル */
export function webServer(
  stack: Stack,
  opts: { name: string; subnetId: string; securityGroupId: string; port: number; files: Record<string, string> },
): ec2.CfnInstance {
  const userData = ec2.UserData.forLinux();
  userData.addCommands('mkdir -p /srv/site');
  for (const [file, body] of Object.entries(opts.files)) {
    userData.addCommands(`cat > /srv/site/${file} <<'EOF_FILE'\n${body.trim()}\nEOF_FILE`);
  }
  userData.addCommands(
    [
      "cat > /etc/systemd/system/shop-web.service <<'EOF_FILE'",
      '[Unit]',
      'Description=Shop web site',
      'After=network.target',
      '[Service]',
      `ExecStart=/usr/bin/python3 -m http.server ${opts.port} --directory /srv/site`,
      'Restart=always',
      '[Install]',
      'WantedBy=multi-user.target',
      'EOF_FILE',
    ].join('\n'),
    'systemctl daemon-reload',
    'systemctl enable --now shop-web.service',
  );
  return new ec2.CfnInstance(stack, 'WebServer', {
    imageId: ec2.MachineImage.latestAmazonLinux2023().getImage(stack).imageId,
    instanceType: 't3.micro',
    creditSpecification: { cpuCredits: 'standard' },
    iamInstanceProfile: ssmProfile(stack).ref,
    metadataOptions: { httpTokens: 'required' },
    networkInterfaces: [
      { deviceIndex: '0', associatePublicIpAddress: true, subnetId: opts.subnetId, groupSet: [opts.securityGroupId] },
    ],
    userData: Fn.base64(userData.render()),
    tags: [{ key: 'Name', value: opts.name }],
  });
}
