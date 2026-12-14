import * as path from 'path';
import { CfnOutput, Duration, RemovalPolicy, Stack, StackProps } from 'aws-cdk-lib';
import { Construct } from 'constructs';
import * as apigwv2 from 'aws-cdk-lib/aws-apigatewayv2';
import { HttpLambdaIntegration } from 'aws-cdk-lib/aws-apigatewayv2-integrations';
import * as cloudwatch from 'aws-cdk-lib/aws-cloudwatch';
import * as cwActions from 'aws-cdk-lib/aws-cloudwatch-actions';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as iot from 'aws-cdk-lib/aws-iot';
import * as sitewise from 'aws-cdk-lib/aws-iotsitewise';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as s3 from 'aws-cdk-lib/aws-s3';
import * as sns from 'aws-cdk-lib/aws-sns';
import * as subscriptions from 'aws-cdk-lib/aws-sns-subscriptions';

/** 設備 1 台分の定義（infra/factory.json） */
export interface EquipmentConfig {
  readonly id: string;
  readonly name: string;
  readonly type: string;
  readonly nominal: { temperature: number; vibration: number; current: number };
  readonly sigma: { temperature: number; vibration: number; current: number };
  readonly position: number;
}

/** 工場・ライン全体の定義（infra/factory.json） */
export interface FactoryConfig {
  readonly factoryName: string;
  readonly lineId: string;
  readonly lineName: string;
  readonly equipment: EquipmentConfig[];
}

export interface FactoryTwinStackProps extends StackProps {
  readonly factory: FactoryConfig;
  readonly anomalyThreshold: number;
  readonly notifyEmail: string;
}

const PROJECT = 'factory-twin';
const ENDPOINT_NAME = `${PROJECT}-rcf`; // SageMaker のエンドポイント名（06 章のスクリプトで作る）
const METRIC_NAMESPACE = 'FactoryTwin';
const MEASUREMENTS = [
  { logicalId: 'temperature', name: 'temperature', unit: 'Celsius' },
  { logicalId: 'vibration', name: 'vibration', unit: 'mm/s' },
  { logicalId: 'current', name: 'current', unit: 'A' },
  { logicalId: 'anomaly_score', name: 'anomaly_score', unit: 'score' },
];

export class FactoryTwinStack extends Stack {
  constructor(scope: Construct, id: string, props: FactoryTwinStackProps) {
    super(scope, id, props);

    const { factory } = props;
    const code = lambda.Code.fromAsset(path.join(__dirname, '..', '..', 'lambda', 'twin'));
    // SiteWise のプロパティエイリアス（データの「宛先の住所」）: /factory-twin/line-a/press-01/temperature
    const aliasOf = (equipmentId: string, measurement: string) =>
      `/${PROJECT}/${factory.lineId}/${equipmentId}/${measurement}`;

    // Lambda ごとにロググループを作る（cdk destroy で一緒に消えるように）
    const logGroup = (name: string) =>
      new logs.LogGroup(this, `${name}Logs`, {
        logGroupName: `/aws/lambda/${PROJECT}-${name.toLowerCase()}`,
        retention: logs.RetentionDays.ONE_WEEK,
        removalPolicy: RemovalPolicy.DESTROY,
      });

    // ------------------------------------------------------------
    // ① S3 バケット（学習データ・モデル）と SageMaker の実行ロール
    // ------------------------------------------------------------
    const mlBucket = new s3.Bucket(this, 'MlBucket', {
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      enforceSSL: true,
      removalPolicy: RemovalPolicy.DESTROY,
      autoDeleteObjects: true, // cdk destroy のときに中身ごと削除する
    });

    // SageMaker が学習ジョブ・推論のときに「名乗る」ロール
    const sageMakerRole = new iam.Role(this, 'SageMakerRole', {
      roleName: `${PROJECT}-sagemaker-role`,
      assumedBy: new iam.ServicePrincipal('sagemaker.amazonaws.com'),
      description: 'Role for SageMaker training jobs and serverless inference', // IAM の説明文は英数字のみ
    });
    mlBucket.grantReadWrite(sageMakerRole);
    sageMakerRole.addToPolicy(
      new iam.PolicyStatement({
        // 組み込みアルゴリズムのコンテナイメージの取得、ログとメトリクスの出力
        actions: [
          'ecr:GetAuthorizationToken',
          'ecr:BatchCheckLayerAvailability',
          'ecr:GetDownloadUrlForLayer',
          'ecr:BatchGetImage',
          'cloudwatch:PutMetricData',
          'logs:CreateLogGroup',
          'logs:CreateLogStream',
          'logs:DescribeLogStreams',
          'logs:PutLogEvents',
        ],
        resources: ['*'],
      }),
    );

    // ------------------------------------------------------------
    // ② IoT SiteWise: アセットモデル（設備の「設計図」とラインの「設計図」）
    // ------------------------------------------------------------
    const variable = (name: string, propertyLogicalId: string, hierarchyLogicalId?: string) => ({
      name,
      value: { propertyLogicalId, hierarchyLogicalId },
    });
    const every5m = { tumbling: { interval: '5m' } };

    const equipmentModel = new sitewise.CfnAssetModel(this, 'EquipmentModel', {
      assetModelName: `${PROJECT}-equipment`,
      assetModelDescription: 'ラインの設備（コンベア・プレス機・モーター）',
      assetModelProperties: [
        // 属性 (Attribute): あまり変わらない値。アセットごとに上書きできる
        { logicalId: 'voltage', name: 'voltage', dataType: 'DOUBLE', unit: 'V', type: { typeName: 'Attribute', attribute: { defaultValue: '200' } } },
        { logicalId: 'power_factor', name: 'power_factor', dataType: 'DOUBLE', type: { typeName: 'Attribute', attribute: { defaultValue: '0.9' } } },
        { logicalId: 'anomaly_threshold', name: 'anomaly_threshold', dataType: 'DOUBLE', type: { typeName: 'Attribute', attribute: { defaultValue: String(props.anomalyThreshold) } } },
        // 測定値 (Measurement): センサーから届く生データ。異常スコアは Lambda が書き込む
        ...MEASUREMENTS.map((m) => ({ logicalId: m.logicalId, name: m.name, dataType: 'DOUBLE', unit: m.unit, type: { typeName: 'Measurement' } })),
        // 変換 (Transform): 届いた値を 1 件ずつ計算し直す
        {
          logicalId: 'power_kw',
          name: 'power_kw',
          dataType: 'DOUBLE',
          unit: 'kW',
          type: {
            typeName: 'Transform',
            transform: {
              expression: 'sqrt(3) * v * i * pf / 1000', // 三相交流の消費電力
              variables: [variable('v', 'voltage'), variable('i', 'current'), variable('pf', 'power_factor')],
            },
          },
        },
        {
          logicalId: 'anomaly_flag',
          name: 'anomaly_flag',
          dataType: 'DOUBLE',
          type: {
            typeName: 'Transform',
            transform: {
              expression: 'gt(score, threshold)', // しきい値を超えたら 1、それ以外は 0
              variables: [variable('score', 'anomaly_score'), variable('threshold', 'anomaly_threshold')],
            },
          },
        },
        // メトリクス (Metric): 一定時間ごとに集計する
        {
          logicalId: 'temperature_avg_5m',
          name: 'temperature_avg_5m',
          dataType: 'DOUBLE',
          unit: 'Celsius',
          type: { typeName: 'Metric', metric: { expression: 'avg(t)', variables: [variable('t', 'temperature')], window: every5m } },
        },
        {
          logicalId: 'vibration_max_5m',
          name: 'vibration_max_5m',
          dataType: 'DOUBLE',
          unit: 'mm/s',
          type: { typeName: 'Metric', metric: { expression: 'max(v)', variables: [variable('v', 'vibration')], window: every5m } },
        },
        {
          logicalId: 'anomaly_count_5m',
          name: 'anomaly_count_5m',
          dataType: 'DOUBLE',
          type: { typeName: 'Metric', metric: { expression: 'sum(f)', variables: [variable('f', 'anomaly_flag')], window: every5m } },
        },
      ],
    });
    equipmentModel.applyRemovalPolicy(RemovalPolicy.DESTROY);

    const lineModel = new sitewise.CfnAssetModel(this, 'LineModel', {
      assetModelName: `${PROJECT}-line`,
      assetModelDescription: '製造ライン（設備をまとめる親）',
      // 階層 (Hierarchy): 「ラインの下に設備がぶら下がる」という親子関係
      assetModelHierarchies: [{ logicalId: 'equipment', name: 'equipment', childAssetModelId: equipmentModel.attrAssetModelId }],
      assetModelProperties: [
        { logicalId: 'line_name', name: 'line_name', dataType: 'STRING', type: { typeName: 'Attribute', attribute: { defaultValue: factory.lineName } } },
        // 子アセット（設備）のメトリクスを、ライン全体で集計する
        {
          logicalId: 'line_vibration_max_5m',
          name: 'line_vibration_max_5m',
          dataType: 'DOUBLE',
          unit: 'mm/s',
          type: { typeName: 'Metric', metric: { expression: 'max(v)', variables: [variable('v', 'vibration_max_5m', 'equipment')], window: every5m } },
        },
        {
          logicalId: 'line_anomaly_count_5m',
          name: 'line_anomaly_count_5m',
          dataType: 'DOUBLE',
          type: { typeName: 'Metric', metric: { expression: 'sum(c)', variables: [variable('c', 'anomaly_count_5m', 'equipment')], window: every5m } },
        },
      ],
    });
    lineModel.applyRemovalPolicy(RemovalPolicy.DESTROY);

    // ------------------------------------------------------------
    // ③ IoT SiteWise: アセット（設計図から作った「実物」）
    // ------------------------------------------------------------
    const equipmentAssets: Record<string, string> = {};
    const equipmentAssetResources = factory.equipment.map((eq) => {
      const asset = new sitewise.CfnAsset(this, `Asset-${eq.id}`, {
        assetName: eq.id,
        assetDescription: `${factory.lineName} の ${eq.name}`,
        assetModelId: equipmentModel.attrAssetModelId,
        // 測定値にエイリアスを付けると、IoT ルールや Lambda から「住所」で書き込める
        assetProperties: MEASUREMENTS.map((m) => ({ logicalId: m.logicalId, alias: aliasOf(eq.id, m.name) })),
      });
      asset.applyRemovalPolicy(RemovalPolicy.DESTROY);
      equipmentAssets[eq.id] = asset.attrAssetId;
      return asset;
    });

    const lineAsset = new sitewise.CfnAsset(this, 'LineAsset', {
      assetName: factory.lineId,
      assetDescription: `${factory.factoryName} ${factory.lineName}`,
      assetModelId: lineModel.attrAssetModelId,
      assetHierarchies: equipmentAssetResources.map((a) => ({ logicalId: 'equipment', childAssetId: a.attrAssetId })),
    });
    lineAsset.applyRemovalPolicy(RemovalPolicy.DESTROY);

    // ------------------------------------------------------------
    // ④ IoT Core: モノ（ラインのゲートウェイ）とデバイス用ポリシー
    // ------------------------------------------------------------
    const thingName = `${PROJECT}-gateway`;
    const thing = new iot.CfnThing(this, 'GatewayThing', { thingName });
    const thingVar = '${iot:Connection.Thing.ThingName}';
    const iotArn = (resource: string) => `arn:aws:iot:${this.region}:${this.account}:${resource}`;
    const devicePolicy = new iot.CfnPolicy(this, 'GatewayPolicy', {
      policyName: 'FactoryTwinGatewayPolicy',
      policyDocument: {
        Version: '2012-10-17',
        Statement: [
          // クライアント ID = モノの名前 のときだけ接続を許可する
          { Effect: 'Allow', Action: 'iot:Connect', Resource: iotArn(`client/${thingVar}`) },
          // 自分のラインのトピックにだけ送信できる: factory/line-a/<設備>/telemetry
          { Effect: 'Allow', Action: 'iot:Publish', Resource: iotArn(`topic/factory/${factory.lineId}/*/telemetry`) },
        ],
      },
    });

    // ------------------------------------------------------------
    // ⑤ Lambda (scorer): SageMaker で異常スコアを計算し、SiteWise と CloudWatch に書き込む
    // ------------------------------------------------------------
    const baselines = Object.fromEntries(factory.equipment.map((eq) => [eq.id, { nominal: eq.nominal, sigma: eq.sigma }]));
    const scorer = new lambda.Function(this, 'ScorerFunction', {
      functionName: `${PROJECT}-scorer`,
      runtime: lambda.Runtime.PYTHON_3_12,
      handler: 'scorer.handler',
      code,
      timeout: Duration.seconds(30), // サーバーレス推論のコールドスタートに備えて長め
      memorySize: 256,
      environment: {
        ENDPOINT_NAME,
        BASELINES: JSON.stringify(baselines),
        ALIAS_PREFIX: `/${PROJECT}/${factory.lineId}`,
        METRIC_NAMESPACE,
      },
      logGroup: logGroup('Scorer'),
    });
    scorer.addToRolePolicy(
      new iam.PolicyStatement({
        actions: ['sagemaker:InvokeEndpoint'],
        resources: [`arn:aws:sagemaker:${this.region}:${this.account}:endpoint/${ENDPOINT_NAME}`],
      }),
    );
    scorer.addToRolePolicy(
      new iam.PolicyStatement({
        actions: ['iotsitewise:BatchPutAssetPropertyValue'],
        resources: [
          `arn:aws:iotsitewise:${this.region}:${this.account}:asset/*`,
          `arn:aws:iotsitewise:${this.region}:${this.account}:time-series/*`,
        ],
      }),
    );
    scorer.addToRolePolicy(
      new iam.PolicyStatement({
        actions: ['cloudwatch:PutMetricData'],
        resources: ['*'], // PutMetricData はリソースを指定できないので、名前空間で絞る
        conditions: { StringEquals: { 'cloudwatch:namespace': METRIC_NAMESPACE } },
      }),
    );

    // ------------------------------------------------------------
    // ⑥ IoT ルール: 届いたテレメトリーを SiteWise と scorer の 2 か所に配る
    // ------------------------------------------------------------
    const ruleRole = new iam.Role(this, 'IotRuleRole', {
      assumedBy: new iam.ServicePrincipal('iot.amazonaws.com'),
    });
    ruleRole.addToPolicy(
      new iam.PolicyStatement({
        actions: ['iotsitewise:BatchPutAssetPropertyValue'],
        resources: [
          `arn:aws:iotsitewise:${this.region}:${this.account}:asset/*`,
          `arn:aws:iotsitewise:${this.region}:${this.account}:time-series/*`,
        ],
      }),
    );
    const ruleErrorLogs = new logs.LogGroup(this, 'IotRuleErrorLogs', {
      logGroupName: `/${PROJECT}/iot-rule-errors`,
      retention: logs.RetentionDays.ONE_WEEK,
      removalPolicy: RemovalPolicy.DESTROY,
    });
    ruleErrorLogs.grantWrite(ruleRole);

    // 測定値ごとに「エイリアス・値・時刻」の組を作る（${...} は IoT ルールの置換テンプレート）
    const siteWiseEntry = (measurement: string) => ({
      propertyAlias: `/${PROJECT}/\${topic(2)}/\${topic(3)}/${measurement}`,
      propertyValues: [
        {
          value: { doubleValue: `\${${measurement}}` },
          timestamp: { timeInSeconds: '${floor(ts / 1000)}', offsetInNanos: '${(ts % 1000) * 1000000}' },
        },
      ],
    });

    const topicRule = new iot.CfnTopicRule(this, 'TelemetryRule', {
      ruleName: 'FactoryTwinTelemetry',
      topicRulePayload: {
        sql: "SELECT *, topic(2) AS lineId, topic(3) AS equipmentId FROM 'factory/+/+/telemetry'",
        awsIotSqlVersion: '2016-03-23',
        ruleDisabled: false,
        actions: [
          {
            iotSiteWise: {
              roleArn: ruleRole.roleArn,
              putAssetPropertyValueEntries: ['temperature', 'vibration', 'current'].map(siteWiseEntry),
            },
          },
          { lambda: { functionArn: scorer.functionArn } },
        ],
        errorAction: {
          cloudwatchLogs: { logGroupName: ruleErrorLogs.logGroupName, roleArn: ruleRole.roleArn },
        },
      },
    });
    topicRule.node.addDependency(ruleRole);
    // アセットより先にルールを消す（削除中に届いたデータが、行き先のないデータストリームとして残らないように）
    equipmentAssetResources.forEach((a) => topicRule.node.addDependency(a));
    scorer.addPermission('AllowIotRule', {
      principal: new iam.ServicePrincipal('iot.amazonaws.com'),
      sourceArn: topicRule.attrArn,
      sourceAccount: this.account,
    });

    // ------------------------------------------------------------
    // ⑦ 通知: SNS トピック + 設備ごとの CloudWatch アラーム
    // ------------------------------------------------------------
    const alertTopic = new sns.Topic(this, 'AlertTopic', {
      topicName: `${PROJECT}-alerts`,
      displayName: 'Factory Twin Alerts',
    });
    if (props.notifyEmail) {
      alertTopic.addSubscription(new subscriptions.EmailSubscription(props.notifyEmail));
    }

    for (const eq of factory.equipment) {
      const alarm = new cloudwatch.Alarm(this, `AnomalyAlarm-${eq.id}`, {
        alarmName: `${PROJECT}-anomaly-${eq.id}`,
        alarmDescription: `${eq.name} (${eq.id}) の異常スコアがしきい値 ${props.anomalyThreshold} を超えました`,
        metric: new cloudwatch.Metric({
          namespace: METRIC_NAMESPACE,
          metricName: 'AnomalyScore',
          dimensionsMap: { EquipmentId: eq.id },
          statistic: cloudwatch.Stats.MAXIMUM,
          period: Duration.minutes(1),
        }),
        threshold: props.anomalyThreshold,
        comparisonOperator: cloudwatch.ComparisonOperator.GREATER_THAN_THRESHOLD,
        evaluationPeriods: 1,
        datapointsToAlarm: 1,
        treatMissingData: cloudwatch.TreatMissingData.NOT_BREACHING,
      });
      alarm.addAlarmAction(new cwActions.SnsAction(alertTopic));
      alarm.addOkAction(new cwActions.SnsAction(alertTopic));
    }

    // ------------------------------------------------------------
    // ⑧ 3D ビュー用 API: API Gateway (HTTP API) + Lambda (api)
    // ------------------------------------------------------------
    const apiFunction = new lambda.Function(this, 'ApiFunction', {
      functionName: `${PROJECT}-api`,
      runtime: lambda.Runtime.PYTHON_3_12,
      handler: 'api.handler',
      code,
      timeout: Duration.seconds(15),
      environment: {
        LINE_ASSET_ID: lineAsset.attrAssetId,
        EQUIPMENT_ASSETS: JSON.stringify(equipmentAssets),
        FACTORY: JSON.stringify(factory),
        ANOMALY_THRESHOLD: String(props.anomalyThreshold),
      },
      logGroup: logGroup('Api'),
    });
    apiFunction.addToRolePolicy(
      new iam.PolicyStatement({
        actions: [
          'iotsitewise:DescribeAsset',
          'iotsitewise:BatchGetAssetPropertyValue',
          'iotsitewise:GetAssetPropertyValue',
          'iotsitewise:GetAssetPropertyValueHistory',
        ],
        resources: [`arn:aws:iotsitewise:${this.region}:${this.account}:asset/*`],
      }),
    );

    // 注意: 学習用のため認証なし。URL を他人に公開しないこと。
    const httpApi = new apigwv2.HttpApi(this, 'TwinApi', {
      apiName: `${PROJECT}-api`,
      corsPreflight: { allowOrigins: ['*'], allowMethods: [apigwv2.CorsHttpMethod.GET] },
    });
    const integration = new HttpLambdaIntegration('TwinIntegration', apiFunction);
    httpApi.addRoutes({ path: '/status', methods: [apigwv2.HttpMethod.GET], integration });
    httpApi.addRoutes({ path: '/history', methods: [apigwv2.HttpMethod.GET], integration });

    // ------------------------------------------------------------
    // ⑨ 出力: 次の手順で使う値
    // ------------------------------------------------------------
    new CfnOutput(this, 'ThingName', { value: thing.thingName! });
    new CfnOutput(this, 'DevicePolicyName', { value: devicePolicy.policyName! });
    new CfnOutput(this, 'MlBucketName', { value: mlBucket.bucketName });
    new CfnOutput(this, 'SageMakerRoleArn', { value: sageMakerRole.roleArn });
    new CfnOutput(this, 'EndpointName', { value: ENDPOINT_NAME });
    new CfnOutput(this, 'LineAssetId', { value: lineAsset.attrAssetId });
    new CfnOutput(this, 'AlertTopicArn', { value: alertTopic.topicArn });
    new CfnOutput(this, 'ApiUrl', { value: httpApi.apiEndpoint });
  }
}
