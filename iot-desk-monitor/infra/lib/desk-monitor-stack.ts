import * as path from 'path';
import { CfnOutput, Duration, RemovalPolicy, Stack, StackProps } from 'aws-cdk-lib';
import { Construct } from 'constructs';
import * as iot from 'aws-cdk-lib/aws-iot';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as kinesis from 'aws-cdk-lib/aws-kinesis';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import * as lambdaEventSources from 'aws-cdk-lib/aws-lambda-event-sources';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
import * as sns from 'aws-cdk-lib/aws-sns';
import * as subscriptions from 'aws-cdk-lib/aws-sns-subscriptions';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as apigwv2 from 'aws-cdk-lib/aws-apigatewayv2';
import { HttpLambdaIntegration } from 'aws-cdk-lib/aws-apigatewayv2-integrations';

export interface DeskMonitorStackProps extends StackProps {
  /** IoT のモノの名前（MQTT のクライアント ID にもなる） */
  readonly thingName: string;
  /** CO2 アラートを受け取るメールアドレス（空なら購読を作らない） */
  readonly alertEmail?: string;
}

export class DeskMonitorStack extends Stack {
  constructor(scope: Construct, id: string, props: DeskMonitorStackProps) {
    super(scope, id, props);

    const lambdaDir = path.join(__dirname, '..', '..', 'lambda');

    // ------------------------------------------------------------
    // 1. Kinesis Data Streams: IoT から届いたデータを一時的に貯める「ベルトコンベア」
    // ------------------------------------------------------------
    const stream = new kinesis.Stream(this, 'TelemetryStream', {
      streamName: 'desk-monitor-stream',
      streamMode: kinesis.StreamMode.PROVISIONED,
      shardCount: 1, // 学習用なので 1 シャードで十分
      retentionPeriod: Duration.hours(24),
    });
    stream.applyRemovalPolicy(RemovalPolicy.DESTROY);

    // ------------------------------------------------------------
    // 2. DynamoDB: センサー値を時系列で保存するテーブル
    //    パーティションキー = deviceId, ソートキー = ts（ミリ秒）
    // ------------------------------------------------------------
    const table = new dynamodb.Table(this, 'ReadingsTable', {
      tableName: 'DeskMonitorReadings',
      partitionKey: { name: 'deviceId', type: dynamodb.AttributeType.STRING },
      sortKey: { name: 'ts', type: dynamodb.AttributeType.NUMBER },
      billingMode: dynamodb.BillingMode.PAY_PER_REQUEST,
      timeToLiveAttribute: 'expiresAt', // 7 日後に自動削除
      removalPolicy: RemovalPolicy.DESTROY,
    });

    // ------------------------------------------------------------
    // 3. SNS: CO2 アラートをメールで通知
    // ------------------------------------------------------------
    const alertTopic = new sns.Topic(this, 'AlertTopic', {
      topicName: 'DeskMonitorAlerts',
      displayName: 'Desk Monitor',
    });
    if (props.alertEmail) {
      alertTopic.addSubscription(new subscriptions.EmailSubscription(props.alertEmail));
    }

    // ------------------------------------------------------------
    // 4. Lambda (processor): Kinesis から読み取り → DynamoDB 保存 → CO2 判定
    // ------------------------------------------------------------
    const processor = new lambda.Function(this, 'ProcessorFunction', {
      functionName: 'desk-monitor-processor',
      runtime: lambda.Runtime.PYTHON_3_12,
      handler: 'index.handler',
      code: lambda.Code.fromAsset(path.join(lambdaDir, 'processor')),
      timeout: Duration.seconds(30),
      environment: {
        TABLE_NAME: table.tableName,
        TOPIC_ARN: alertTopic.topicArn,
        CO2_ALERT_PPM: '1000',
        CO2_RECOVER_PPM: '800',
        RETENTION_DAYS: '7',
      },
      logGroup: new logs.LogGroup(this, 'ProcessorLogs', {
        logGroupName: '/aws/lambda/desk-monitor-processor',
        retention: logs.RetentionDays.ONE_WEEK,
        removalPolicy: RemovalPolicy.DESTROY,
      }),
    });
    table.grantReadWriteData(processor);
    alertTopic.grantPublish(processor);
    processor.addEventSource(
      new lambdaEventSources.KinesisEventSource(stream, {
        startingPosition: lambda.StartingPosition.LATEST,
        batchSize: 100,
        maxBatchingWindow: Duration.seconds(5),
        retryAttempts: 3,
      }),
    );

    // ------------------------------------------------------------
    // 5. IoT Core: モノ・デバイス用ポリシー・ルール
    // ------------------------------------------------------------
    const thing = new iot.CfnThing(this, 'DeskThing', { thingName: props.thingName });

    // ポリシー変数 ${iot:Connection.Thing.ThingName} は「接続してきたモノの名前」に置き換わる。
    // そのため、各デバイスは自分のトピックにしか読み書きできない。
    const thingVar = '${iot:Connection.Thing.ThingName}';
    const iotArn = (resource: string) => `arn:aws:iot:${this.region}:${this.account}:${resource}`;
    const devicePolicy = new iot.CfnPolicy(this, 'DevicePolicy', {
      policyName: 'DeskMonitorDevicePolicy',
      policyDocument: {
        Version: '2012-10-17',
        Statement: [
          {
            Effect: 'Allow',
            Action: 'iot:Connect',
            Resource: iotArn(`client/${thingVar}`),
          },
          {
            Effect: 'Allow',
            Action: 'iot:Publish',
            Resource: [
              iotArn(`topic/desk/${thingVar}/telemetry`),
              iotArn(`topic/$aws/things/${thingVar}/shadow/get`),
              iotArn(`topic/$aws/things/${thingVar}/shadow/update`),
            ],
          },
          {
            Effect: 'Allow',
            Action: 'iot:Subscribe',
            Resource: [
              iotArn(`topicfilter/$aws/things/${thingVar}/shadow/get/*`),
              iotArn(`topicfilter/$aws/things/${thingVar}/shadow/update/*`),
            ],
          },
          {
            Effect: 'Allow',
            Action: 'iot:Receive',
            Resource: [
              iotArn(`topic/$aws/things/${thingVar}/shadow/get/*`),
              iotArn(`topic/$aws/things/${thingVar}/shadow/update/*`),
            ],
          },
        ],
      },
    });

    // ルールが Kinesis に書き込むためのロール
    const ruleRole = new iam.Role(this, 'IotRuleRole', {
      assumedBy: new iam.ServicePrincipal('iot.amazonaws.com'),
    });
    stream.grantWrite(ruleRole);

    // ルールの失敗を記録するロググループ（トラブル時に見る場所）
    const ruleErrorLogs = new logs.LogGroup(this, 'IotRuleErrorLogs', {
      logGroupName: '/desk-monitor/iot-rule-errors',
      retention: logs.RetentionDays.ONE_WEEK,
      removalPolicy: RemovalPolicy.DESTROY,
    });
    ruleErrorLogs.grantWrite(ruleRole);

    const topicRule = new iot.CfnTopicRule(this, 'TelemetryRule', {
      ruleName: 'DeskTelemetryToKinesis',
      topicRulePayload: {
        sql: "SELECT *, topic(2) AS deviceId, timestamp() AS receivedAt FROM 'desk/+/telemetry'",
        awsIotSqlVersion: '2016-03-23',
        ruleDisabled: false,
        actions: [
          {
            kinesis: {
              streamName: stream.streamName,
              partitionKey: '${topic(2)}',
              roleArn: ruleRole.roleArn,
            },
          },
        ],
        errorAction: {
          cloudwatchLogs: {
            logGroupName: ruleErrorLogs.logGroupName,
            roleArn: ruleRole.roleArn,
          },
        },
      },
    });
    topicRule.node.addDependency(ruleRole);

    // ------------------------------------------------------------
    // 6. ダッシュボード用 API: API Gateway (HTTP API) + Lambda (api)
    // ------------------------------------------------------------
    const apiFunction = new lambda.Function(this, 'ApiFunction', {
      functionName: 'desk-monitor-api',
      runtime: lambda.Runtime.PYTHON_3_12,
      handler: 'index.handler',
      code: lambda.Code.fromAsset(path.join(lambdaDir, 'api')),
      timeout: Duration.seconds(10),
      environment: { TABLE_NAME: table.tableName },
      logGroup: new logs.LogGroup(this, 'ApiLogs', {
        logGroupName: '/aws/lambda/desk-monitor-api',
        retention: logs.RetentionDays.ONE_WEEK,
        removalPolicy: RemovalPolicy.DESTROY,
      }),
    });
    table.grantReadData(apiFunction);

    // 注意: 学習用のため認証なし。URL を他人に公開しないこと。
    const httpApi = new apigwv2.HttpApi(this, 'DashboardApi', {
      apiName: 'desk-monitor-api',
      corsPreflight: {
        allowOrigins: ['*'],
        allowMethods: [apigwv2.CorsHttpMethod.GET],
      },
    });
    httpApi.addRoutes({
      path: '/readings',
      methods: [apigwv2.HttpMethod.GET],
      integration: new HttpLambdaIntegration('ReadingsIntegration', apiFunction),
    });

    // ------------------------------------------------------------
    // 7. 出力: 次の手順で使う値
    // ------------------------------------------------------------
    new CfnOutput(this, 'ThingName', { value: thing.thingName! });
    new CfnOutput(this, 'DevicePolicyName', { value: devicePolicy.policyName! });
    new CfnOutput(this, 'StreamName', { value: stream.streamName });
    new CfnOutput(this, 'TableName', { value: table.tableName });
    new CfnOutput(this, 'AlertTopicArn', { value: alertTopic.topicArn });
    new CfnOutput(this, 'ApiUrl', { value: `${httpApi.apiEndpoint}/readings` });
  }
}
