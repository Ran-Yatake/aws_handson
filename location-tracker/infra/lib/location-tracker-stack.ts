import * as path from 'path';
import { CfnOutput, Duration, RemovalPolicy, Stack, StackProps } from 'aws-cdk-lib';
import { Construct } from 'constructs';
import * as iot from 'aws-cdk-lib/aws-iot';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as location from 'aws-cdk-lib/aws-location';
import * as events from 'aws-cdk-lib/aws-events';
import * as targets from 'aws-cdk-lib/aws-events-targets';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
import * as sns from 'aws-cdk-lib/aws-sns';
import * as subscriptions from 'aws-cdk-lib/aws-sns-subscriptions';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as apigwv2 from 'aws-cdk-lib/aws-apigatewayv2';
import { HttpLambdaIntegration } from 'aws-cdk-lib/aws-apigatewayv2-integrations';

export interface LocationTrackerStackProps extends StackProps {
  /** IoT のモノの名前（MQTT のクライアント ID、トラッカーのデバイス ID にもなる） */
  readonly thingName: string;
  /** 到着・出発の通知を受け取るメールアドレス（空なら購読を作らない） */
  readonly alertEmail?: string;
}

export class LocationTrackerStack extends Stack {
  constructor(scope: Construct, id: string, props: LocationTrackerStackProps) {
    super(scope, id, props);

    const lambdaDir = path.join(__dirname, '..', '..', 'lambda');

    // ------------------------------------------------------------
    // 1. Amazon Location Service: トラッカー（位置の台帳）とジオフェンス（仮想の柵）
    // ------------------------------------------------------------
    const tracker = new location.CfnTracker(this, 'Tracker', {
      trackerName: 'DeliveryTracker',
      // TimeBased: ジオフェンスの判定は毎回行い、位置の「保存」は 30 秒に 1 回までにする
      positionFiltering: 'TimeBased',
      description: '配送バイクの位置を記録するトラッカー',
    });

    const geofenceCollection = new location.CfnGeofenceCollection(this, 'GeofenceCollection', {
      collectionName: 'DeliveryGeofences',
      description: '配送センターとお客様の場所を囲むジオフェンス',
    });

    // トラッカーとジオフェンスコレクションを関連付ける（= トラッカーコンシューマー）
    // これで、位置が更新されるたびに自動で「柵の内側か外側か」が判定される
    new location.CfnTrackerConsumer(this, 'TrackerConsumer', {
      trackerName: tracker.trackerName,
      consumerArn: geofenceCollection.attrArn,
    }).addResourceDependency(tracker);

    // 地図を表示するための API キー（地図タイルの取得だけを許可した「合鍵」）
    const mapKey = new location.CfnAPIKey(this, 'MapApiKey', {
      keyName: 'DeliveryMapKey',
      description: 'ダッシュボードの地図表示用（学習用）',
      noExpiry: true,
      forceDelete: true, // cdk destroy で確実に削除できるようにする
      restrictions: {
        allowActions: ['geo-maps:GetTile', 'geo-maps:GetStaticMap'],
        allowResources: [`arn:aws:geo-maps:${this.region}::provider/default`],
      },
    });

    // ------------------------------------------------------------
    // 2. DynamoDB: 到着・出発イベントの記録
    //    パーティションキー = deviceId, ソートキー = sampleTime（ISO 8601 文字列）
    // ------------------------------------------------------------
    const eventsTable = new dynamodb.Table(this, 'GeofenceEventsTable', {
      tableName: 'TrackerGeofenceEvents',
      partitionKey: { name: 'deviceId', type: dynamodb.AttributeType.STRING },
      sortKey: { name: 'sampleTime', type: dynamodb.AttributeType.STRING },
      billingMode: dynamodb.BillingMode.PAY_PER_REQUEST,
      timeToLiveAttribute: 'expiresAt', // 30 日後に自動削除
      removalPolicy: RemovalPolicy.DESTROY,
    });

    // ------------------------------------------------------------
    // 3. SNS: 到着・出発をメールで通知
    // ------------------------------------------------------------
    const alertTopic = new sns.Topic(this, 'AlertTopic', {
      topicName: 'TrackerAlerts',
      displayName: 'Delivery Tracker',
    });
    if (props.alertEmail) {
      alertTopic.addSubscription(new subscriptions.EmailSubscription(props.alertEmail));
    }

    // ------------------------------------------------------------
    // 4. EventBridge + Lambda (geofence_handler)
    //    Location Service はジオフェンスの出入りを EventBridge に自動で送る
    // ------------------------------------------------------------
    const geofenceHandler = new lambda.Function(this, 'GeofenceHandlerFunction', {
      functionName: 'location-tracker-geofence-handler',
      runtime: lambda.Runtime.PYTHON_3_12,
      handler: 'index.handler',
      code: lambda.Code.fromAsset(path.join(lambdaDir, 'geofence_handler')),
      timeout: Duration.seconds(10),
      environment: {
        TABLE_NAME: eventsTable.tableName,
        TOPIC_ARN: alertTopic.topicArn,
        RETENTION_DAYS: '30',
      },
      logGroup: new logs.LogGroup(this, 'GeofenceHandlerLogs', {
        logGroupName: '/aws/lambda/location-tracker-geofence-handler',
        retention: logs.RetentionDays.ONE_WEEK,
        removalPolicy: RemovalPolicy.DESTROY,
      }),
    });
    eventsTable.grantWriteData(geofenceHandler);
    alertTopic.grantPublish(geofenceHandler);

    new events.Rule(this, 'GeofenceEventRule', {
      ruleName: 'LocationGeofenceEventRule',
      description: 'DeliveryGeofences の出入りイベントを Lambda に届ける',
      eventPattern: {
        source: ['aws.geo'],
        detailType: ['Location Geofence Event'],
      },
      targets: [new targets.LambdaFunction(geofenceHandler, { retryAttempts: 2 })],
    });

    // ------------------------------------------------------------
    // 5. IoT Core: モノ・デバイス用ポリシー・ルール
    // ------------------------------------------------------------
    const thing = new iot.CfnThing(this, 'DeliveryThing', { thingName: props.thingName });

    // ポリシー変数: 接続してきたモノの名前に置き換わる → 自分のトピックにしか送れない
    const thingVar = '${iot:Connection.Thing.ThingName}';
    const iotArn = (resource: string) => `arn:aws:iot:${this.region}:${this.account}:${resource}`;
    const devicePolicy = new iot.CfnPolicy(this, 'DevicePolicy', {
      policyName: 'LocationTrackerDevicePolicy',
      policyDocument: {
        Version: '2012-10-17',
        Statement: [
          { Effect: 'Allow', Action: 'iot:Connect', Resource: iotArn(`client/${thingVar}`) },
          { Effect: 'Allow', Action: 'iot:Publish', Resource: iotArn(`topic/tracker/${thingVar}/location`) },
        ],
      },
    });

    // ルールが Location Service に書き込むためのロール
    const ruleRole = new iam.Role(this, 'IotRuleRole', {
      assumedBy: new iam.ServicePrincipal('iot.amazonaws.com'),
    });
    ruleRole.addToPolicy(
      new iam.PolicyStatement({
        actions: ['geo:BatchUpdateDevicePosition'],
        resources: [tracker.attrArn],
      }),
    );

    const ruleErrorLogs = new logs.LogGroup(this, 'IotRuleErrorLogs', {
      logGroupName: '/location-tracker/iot-rule-errors',
      retention: logs.RetentionDays.ONE_WEEK,
      removalPolicy: RemovalPolicy.DESTROY,
    });
    ruleErrorLogs.grantWrite(ruleRole);

    const topicRule = new iot.CfnTopicRule(this, 'LocationRule', {
      ruleName: 'TrackerLocationToLocationService',
      topicRulePayload: {
        sql: "SELECT * FROM 'tracker/+/location'",
        awsIotSqlVersion: '2016-03-23',
        ruleDisabled: false,
        actions: [
          {
            // ${ } は代入テンプレート: メッセージの値やトピックの一部が埋め込まれる
            location: {
              trackerName: tracker.trackerName,
              deviceId: '${topic(2)}',
              latitude: '${lat}',
              longitude: '${lon}',
              timestamp: { value: '${ts}', unit: 'MILLISECONDS' },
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
      functionName: 'location-tracker-api',
      runtime: lambda.Runtime.PYTHON_3_12,
      handler: 'index.handler',
      code: lambda.Code.fromAsset(path.join(lambdaDir, 'api')),
      timeout: Duration.seconds(10),
      environment: {
        TABLE_NAME: eventsTable.tableName,
        TRACKER_NAME: tracker.trackerName,
        COLLECTION_NAME: geofenceCollection.collectionName,
      },
      logGroup: new logs.LogGroup(this, 'ApiLogs', {
        logGroupName: '/aws/lambda/location-tracker-api',
        retention: logs.RetentionDays.ONE_WEEK,
        removalPolicy: RemovalPolicy.DESTROY,
      }),
    });
    eventsTable.grantReadData(apiFunction);
    apiFunction.addToRolePolicy(
      new iam.PolicyStatement({
        actions: ['geo:GetDevicePositionHistory'],
        resources: [tracker.attrArn],
      }),
    );
    apiFunction.addToRolePolicy(
      new iam.PolicyStatement({
        actions: ['geo:ListGeofences'],
        resources: [geofenceCollection.attrArn],
      }),
    );

    // 注意: 学習用のため認証なし。URL を他人に公開しないこと。
    const httpApi = new apigwv2.HttpApi(this, 'DashboardApi', {
      apiName: 'location-tracker-api',
      corsPreflight: {
        allowOrigins: ['*'],
        allowMethods: [apigwv2.CorsHttpMethod.GET],
      },
    });
    const integration = new HttpLambdaIntegration('ApiIntegration', apiFunction);
    for (const route of ['/positions', '/geofences', '/events']) {
      httpApi.addRoutes({ path: route, methods: [apigwv2.HttpMethod.GET], integration });
    }

    // ------------------------------------------------------------
    // 7. 出力: 次の手順で使う値
    // ------------------------------------------------------------
    new CfnOutput(this, 'ThingName', { value: thing.thingName! });
    new CfnOutput(this, 'DevicePolicyName', { value: devicePolicy.policyName! });
    new CfnOutput(this, 'TrackerName', { value: tracker.trackerName });
    new CfnOutput(this, 'GeofenceCollectionName', { value: geofenceCollection.collectionName });
    new CfnOutput(this, 'MapApiKeyName', { value: mapKey.keyName });
    new CfnOutput(this, 'AlertTopicArn', { value: alertTopic.topicArn });
    new CfnOutput(this, 'ApiUrl', { value: httpApi.apiEndpoint });
    new CfnOutput(this, 'Region', { value: this.region });
  }
}
