import * as path from 'path';
import { Duration, RemovalPolicy } from 'aws-cdk-lib';
import * as apigw from 'aws-cdk-lib/aws-apigateway';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import * as logs from 'aws-cdk-lib/aws-logs';
import { Construct } from 'constructs';

export interface ReservationApiProps {
  /** 名前の前につける文字（例: backup-dr-drill） */
  readonly project: string;
  /** primary（東京）か dr（大阪） */
  readonly siteRole: 'primary' | 'dr';
  /** 予約のテーブル名（大阪ではリストアするまで存在しない） */
  readonly tableName: string;
  /** 擬似障害のスイッチ（SSM パラメータ名）。なければ空 */
  readonly maintenanceParam?: string;
}

/**
 * 予約 API の部品（東京・大阪で同じものを使う）。
 * Lambda（Python 3.12）+ 明示的なロググループ + API Gateway（REST・リージョン）。
 */
export class ReservationApi extends Construct {
  readonly fn: lambda.Function;
  readonly api: apigw.LambdaRestApi;

  constructor(scope: Construct, id: string, props: ReservationApiProps) {
    super(scope, id);
    const fnName = `${props.project}-api-${props.siteRole}`;

    // ロググループは自分で作る（保存 1 週間・cdk destroy で消える）。logRetention は非推奨なので使わない
    const logGroup = new logs.LogGroup(this, 'Logs', {
      logGroupName: `/aws/lambda/${fnName}`,
      retention: logs.RetentionDays.ONE_WEEK,
      removalPolicy: RemovalPolicy.DESTROY,
    });

    this.fn = new lambda.Function(this, 'Fn', {
      functionName: fnName,
      runtime: lambda.Runtime.PYTHON_3_12,
      architecture: lambda.Architecture.ARM_64,
      handler: 'app.handler',
      code: lambda.Code.fromAsset(path.join(__dirname, '..', '..', 'lambda', 'api'), {
        exclude: ['**/__pycache__', '**/*.pyc'],
      }),
      memorySize: 256,
      timeout: Duration.seconds(10),
      logGroup,
      environment: {
        TABLE_NAME: props.tableName,
        SITE_ROLE: props.siteRole,
        MAINTENANCE_PARAM: props.maintenanceParam ?? '',
      },
      description: `Minamo reservation API (${props.siteRole}) for the backup/DR drill`,
    });

    // 学習用：認証なしの API（本番は Cognito や IAM の認証を付ける）
    this.api = new apigw.LambdaRestApi(this, 'Api', {
      restApiName: `${props.project}-api-${props.siteRole}`,
      handler: this.fn,
      proxy: true,
      endpointTypes: [apigw.EndpointType.REGIONAL],
      cloudWatchRole: false, // アカウント全体の設定（API Gateway の CloudWatch ロール）には触らない
      deployOptions: {
        stageName: 'prod',
        throttlingRateLimit: 20,
        throttlingBurstLimit: 40,
      },
      defaultCorsPreflightOptions: {
        allowOrigins: apigw.Cors.ALL_ORIGINS,
        allowMethods: ['GET', 'POST', 'OPTIONS'],
        allowHeaders: ['Content-Type'],
      },
    });
  }
}
