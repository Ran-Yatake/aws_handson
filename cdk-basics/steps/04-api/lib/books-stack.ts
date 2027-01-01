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

// アセット（一緒に送るファイル）の場所
const LAMBDA_DIR = path.join(__dirname, '../../../infra/lambda/book_api');
const COVERS_DIR = path.join(__dirname, '../../../infra/assets/covers');

export class BooksStack extends cdk.Stack {
  constructor(scope: Construct, id: string, props?: cdk.StackProps) {
    super(scope, id, props);

    // ① 本の表紙を入れるバケット（非公開）
    const covers = new s3.Bucket(this, 'Covers', {
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      enforceSSL: true,
      removalPolicy: cdk.RemovalPolicy.DESTROY,
      autoDeleteObjects: true,
    });

    // ② 本のデータを入れる表
    const table = new dynamodb.TableV2(this, 'Books', {
      partitionKey: { name: 'bookId', type: dynamodb.AttributeType.STRING },
      billing: dynamodb.Billing.onDemand(),
      removalPolicy: cdk.RemovalPolicy.DESTROY,
    });

    // ③ 手元の表紙の画像を、デプロイのたびにバケットへ送る
    new s3deploy.BucketDeployment(this, 'UploadCovers', {
      sources: [s3deploy.Source.asset(COVERS_DIR)],
      destinationBucket: covers,
      logGroup: new logs.LogGroup(this, 'UploadCoversLogs', {
        retention: logs.RetentionDays.ONE_WEEK,
        removalPolicy: cdk.RemovalPolicy.DESTROY,
      }),
    });

    // ④ API の本体（Lambda）と、そのログ
    const apiLogs = new logs.LogGroup(this, 'BookApiLogs', {
      retention: logs.RetentionDays.ONE_WEEK,
      removalPolicy: cdk.RemovalPolicy.DESTROY,
    });
    const fn = new lambda.Function(this, 'BookApiFunction', {
      runtime: lambda.Runtime.PYTHON_3_13,
      architecture: lambda.Architecture.ARM_64,
      handler: 'app.handler',
      code: lambda.Code.fromAsset(LAMBDA_DIR),
      memorySize: 256,
      timeout: cdk.Duration.seconds(10),
      logGroup: apiLogs,
      environment: {
        TABLE_NAME: table.tableName,
        COVERS_BUCKET: covers.bucketName,
        STAGE_LABEL: 'practice',
      },
    });

    // ⑤ Lambda に、読むための権限だけを渡す
    table.grants.readData(fn);
    covers.grants.read(fn);

    // ⑥ インターネットからの入り口（HTTP API）
    const api = new apigwv2.HttpApi(this, 'BookHttpApi', { createDefaultStage: false });
    const stage = api.addStage('Stage', {
      stageName: '$default',
      autoDeploy: true,
      throttle: { rateLimit: 10, burstLimit: 20 },
    });
    const integration = new HttpLambdaIntegration('BookApiIntegration', fn);
    for (const routePath of ['/', '/books', '/books/{bookId}', '/recommend']) {
      api.addRoutes({ path: routePath, methods: [apigwv2.HttpMethod.GET], integration });
    }

    // ⑦ デプロイの後に画面へ出す値
    new cdk.CfnOutput(this, 'CoversBucketName', { value: covers.bucketName });
    new cdk.CfnOutput(this, 'BooksTableName', { value: table.tableName });
    new cdk.CfnOutput(this, 'ApiUrl', { value: stage.url });
  }
}
