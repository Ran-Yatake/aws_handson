import * as path from 'path';
import * as cdk from 'aws-cdk-lib';
import * as apigwv2 from 'aws-cdk-lib/aws-apigatewayv2';
import { HttpLambdaIntegration } from 'aws-cdk-lib/aws-apigatewayv2-integrations';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as s3 from 'aws-cdk-lib/aws-s3';
import * as s3deploy from 'aws-cdk-lib/aws-s3-deployment';
import { Construct } from 'constructs';

const APP_DIR = path.join(__dirname, '../../app');

// ① Terraform 版の variables.tf に当たるところ
export interface NoticeBoardStackProps extends cdk.StackProps {
  readonly environment: string;
  readonly memorySize?: number;
  readonly rateLimit?: number;
  readonly protectData?: boolean;
}

/** Terraform 版の modules/notice_board と、同じ構成を作るスタック */
export class NoticeBoardStack extends cdk.Stack {
  constructor(scope: Construct, id: string, props: NoticeBoardStackProps) {
    super(scope, id, props);

    const name = `hinata-${props.environment}`;
    const rateLimit = props.rateLimit ?? 10;
    const protectData = props.protectData ?? false;
    const removalPolicy = protectData ? cdk.RemovalPolicy.RETAIN : cdk.RemovalPolicy.DESTROY;

    // ② storage.tf：バケット・公開の停止・表
    const flyers = new s3.Bucket(this, 'Flyers', {
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      removalPolicy,
      autoDeleteObjects: !protectData,
    });

    const table = new dynamodb.TableV2(this, 'Notices', {
      tableName: `${name}-notices`,
      partitionKey: { name: 'noticeId', type: dynamodb.AttributeType.STRING },
      billing: dynamodb.Billing.onDemand(),
      removalPolicy,
      deletionProtection: protectData,
      pointInTimeRecoverySpecification: { pointInTimeRecoveryEnabled: protectData },
    });

    // ③ storage.tf の aws_s3_object：CDK では、裏で Lambda が動いてコピーする
    new s3deploy.BucketDeployment(this, 'UploadFlyers', {
      sources: [s3deploy.Source.asset(path.join(APP_DIR, 'flyers'))],
      destinationBucket: flyers,
      logGroup: new logs.LogGroup(this, 'UploadLogs', {
        logGroupName: `/aws/lambda/${name}-upload`,
        retention: logs.RetentionDays.ONE_WEEK,
        removalPolicy: cdk.RemovalPolicy.DESTROY,
      }),
    });

    // ④ lambda.tf：zip・ログ・実行ロール・関数
    const api = new lambda.Function(this, 'Api', {
      functionName: `${name}-api`,
      runtime: lambda.Runtime.PYTHON_3_13,
      architecture: lambda.Architecture.ARM_64,
      handler: 'app.handler',
      code: lambda.Code.fromAsset(path.join(APP_DIR, 'lambda/notice_api')),
      memorySize: props.memorySize ?? 256,
      timeout: cdk.Duration.seconds(10),
      logGroup: new logs.LogGroup(this, 'ApiLogs', {
        logGroupName: `/aws/lambda/${name}-api`,
        retention: logs.RetentionDays.ONE_WEEK,
        removalPolicy: cdk.RemovalPolicy.DESTROY,
      }),
      environment: {
        TABLE_NAME: table.tableName,
        FLYERS_BUCKET: flyers.bucketName,
        STAGE_LABEL: props.environment,
      },
    });

    // ⑤ aws_iam_role_policy に当たるところ。権限の中身は、CDK が組み立てる
    table.grants.readData(api);
    flyers.grants.read(api);

    // ⑥ api.tf：入り口・ルート・ステージ。呼び出しの許可も、CDK が付ける
    const httpApi = new apigwv2.HttpApi(this, 'HttpApi', {
      apiName: `${name}-api`,
      createDefaultStage: false,
    });
    const stage = httpApi.addStage('Stage', {
      stageName: '$default',
      autoDeploy: true,
      throttle: { rateLimit, burstLimit: rateLimit * 2 },
    });
    const integration = new HttpLambdaIntegration('Lambda', api);
    for (const routePath of ['/', '/notices', '/notices/{noticeId}']) {
      httpApi.addRoutes({ path: routePath, methods: [apigwv2.HttpMethod.GET], integration });
    }

    // ⑦ outputs.tf
    new cdk.CfnOutput(this, 'ApiUrl', { value: stage.url });
    new cdk.CfnOutput(this, 'TableName', { value: table.tableName });
    new cdk.CfnOutput(this, 'FlyersBucketName', { value: flyers.bucketName });
  }
}
