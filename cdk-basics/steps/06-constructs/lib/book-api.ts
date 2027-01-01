import * as path from 'path';
import * as cdk from 'aws-cdk-lib';
import * as apigwv2 from 'aws-cdk-lib/aws-apigatewayv2';
import { HttpLambdaIntegration } from 'aws-cdk-lib/aws-apigatewayv2-integrations';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as s3 from 'aws-cdk-lib/aws-s3';
import { Construct } from 'constructs';

const LAMBDA_DIR = path.join(__dirname, '../../../infra/lambda/book_api');

// ① この部品を使う人が渡すもの（? が付いたものは、省略できる）
export interface BookApiProps {
  readonly table: dynamodb.TableV2;
  readonly covers: s3.Bucket;
  readonly stageLabel: string;
  readonly memorySize?: number;
  readonly logRetention?: logs.RetentionDays;
  readonly rateLimit?: number;
}

/** 「おすすめ本」API の部品：Lambda・ログ・HTTP API をひとまとめにしたもの */
export class BookApi extends Construct {
  // ② 部品の外から見える値
  public readonly url: string;
  public readonly handler: lambda.Function;

  constructor(scope: Construct, id: string, props: BookApiProps) {
    super(scope, id);

    const rateLimit = props.rateLimit ?? 10;

    // ③ Lambda と、そのログ
    this.handler = new lambda.Function(this, 'Function', {
      runtime: lambda.Runtime.PYTHON_3_13,
      architecture: lambda.Architecture.ARM_64,
      handler: 'app.handler',
      code: lambda.Code.fromAsset(LAMBDA_DIR),
      memorySize: props.memorySize ?? 256,
      timeout: cdk.Duration.seconds(10),
      logGroup: new logs.LogGroup(this, 'Logs', {
        retention: props.logRetention ?? logs.RetentionDays.ONE_WEEK,
        removalPolicy: cdk.RemovalPolicy.DESTROY,
      }),
      environment: {
        TABLE_NAME: props.table.tableName,
        COVERS_BUCKET: props.covers.bucketName,
        STAGE_LABEL: props.stageLabel,
      },
    });

    // ④ 読むための権限だけを渡す
    props.table.grants.readData(this.handler);
    props.covers.grants.read(this.handler);

    // ⑤ インターネットからの入り口
    const api = new apigwv2.HttpApi(this, 'HttpApi', { createDefaultStage: false });
    const stage = api.addStage('Stage', {
      stageName: '$default',
      autoDeploy: true,
      throttle: { rateLimit, burstLimit: rateLimit * 2 },
    });
    const integration = new HttpLambdaIntegration('Integration', this.handler);
    for (const routePath of ['/', '/books', '/books/{bookId}', '/recommend']) {
      api.addRoutes({ path: routePath, methods: [apigwv2.HttpMethod.GET], integration });
    }
    this.url = stage.url;
  }
}
