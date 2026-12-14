import * as fs from 'fs';
import * as path from 'path';
import { Aws, CfnOutput, Duration, RemovalPolicy, Stack, StackProps } from 'aws-cdk-lib';
import { Construct } from 'constructs';
import * as apigwv2 from 'aws-cdk-lib/aws-apigatewayv2';
import { HttpUserPoolAuthorizer } from 'aws-cdk-lib/aws-apigatewayv2-authorizers';
import { HttpLambdaIntegration } from 'aws-cdk-lib/aws-apigatewayv2-integrations';
import * as cognito from 'aws-cdk-lib/aws-cognito';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import * as elasticache from 'aws-cdk-lib/aws-elasticache';
import * as gamelift from 'aws-cdk-lib/aws-gamelift';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as sns from 'aws-cdk-lib/aws-sns';
import * as subs from 'aws-cdk-lib/aws-sns-subscriptions';

export interface GameMatchmakingStackProps extends StackProps {
  /** VPC のサブネットを置く AZ（固定値。lookup はしない） */
  readonly availabilityZones: string[];
  /** Anywhere フリートのカスタムロケーション名（custom- で始める） */
  readonly customLocationName: string;
  /** FlexMatch のルールセット（JSON ファイル。infra/ からの相対パス） */
  readonly ruleSetFile: string;
  /** ルールセットの版。ルールセットは作成後に変更できないので、変えるたびに 1 増やす */
  readonly ruleSetVersion: number;
  /** マッチングの最大待ち時間（秒） */
  readonly matchmakingTimeoutSeconds: number;
  /** ゲームセッションの配置（サーバー探し）の最大待ち時間（秒） */
  readonly queueTimeoutSeconds: number;
  /** Valkey のメジャーバージョン */
  readonly valkeyMajorVersion: string;
  /** キャッシュのデータ量の上限（GB）。上限を決めておくと費用が青天井にならない */
  readonly cacheMaxDataGb: number;
  /** キャッシュの処理量（ECPU/秒）の上限 */
  readonly cacheMaxEcpuPerSecond: number;
}

export class GameMatchmakingStack extends Stack {
  constructor(scope: Construct, id: string, props: GameMatchmakingStackProps) {
    super(scope, id, props);

    const project = 'game-matchmaking';
    const lambdaDir = path.join(__dirname, '..', '..', 'lambda', 'game');

    // Lambda ごとに保存期間 1 週間のロググループを作り、cdk destroy で消す
    const logGroupFor = (name: string) =>
      new logs.LogGroup(this, `${name}Logs`, {
        logGroupName: `/aws/lambda/${project}-${name}`,
        retention: logs.RetentionDays.ONE_WEEK,
        removalPolicy: RemovalPolicy.DESTROY,
      });

    // ------------------------------------------------------------
    // ① VPC: Valkey を置くネットワーク。NAT ゲートウェイは作らない
    // ------------------------------------------------------------
    const vpc = new ec2.Vpc(this, 'Vpc', {
      vpcName: `${project}-vpc`,
      ipAddresses: ec2.IpAddresses.cidr('10.40.0.0/16'),
      availabilityZones: props.availabilityZones,
      natGateways: 0, // NAT ゲートウェイは時間課金なので作らない
      subnetConfiguration: [{ name: 'isolated', subnetType: ec2.SubnetType.PRIVATE_ISOLATED, cidrMask: 24 }],
    });
    // DynamoDB へはゲートウェイ型の VPC エンドポイントで行く（ゲートウェイ型は無料）
    vpc.addGatewayEndpoint('DynamoDbEndpoint', { service: ec2.GatewayVpcEndpointAwsService.DYNAMODB });

    const lambdaSg = new ec2.SecurityGroup(this, 'VpcLambdaSg', {
      vpc,
      securityGroupName: `${project}-lambda-sg`,
      description: 'Lambda functions that talk to Valkey',
      allowAllOutbound: true,
    });
    const cacheSg = new ec2.SecurityGroup(this, 'CacheSg', {
      vpc,
      securityGroupName: `${project}-cache-sg`,
      description: 'ElastiCache Serverless for Valkey',
      allowAllOutbound: false,
    });
    // Lambda からだけ 6379（書き込み・読み込み）と 6380（レプリカからの読み込み）を許可する
    cacheSg.addIngressRule(lambdaSg, ec2.Port.tcpRange(6379, 6380), 'Valkey from Lambda');

    // ------------------------------------------------------------
    // ② ElastiCache Serverless for Valkey: リーダーボード（Sorted Set）
    // ------------------------------------------------------------
    const isolatedSubnetIds = vpc.selectSubnets({ subnetType: ec2.SubnetType.PRIVATE_ISOLATED }).subnetIds;
    const cache = new elasticache.CfnServerlessCache(this, 'LeaderboardCache', {
      serverlessCacheName: `${project}-cache`,
      engine: 'valkey',
      majorEngineVersion: props.valkeyMajorVersion,
      description: 'Star Pick leaderboard',
      subnetIds: isolatedSubnetIds,
      securityGroupIds: [cacheSg.securityGroupId],
      // 上限を決めておく（学習用。上限に達すると遅くなる・書き込めなくなるが、費用は増え続けない）
      cacheUsageLimits: {
        dataStorage: { maximum: props.cacheMaxDataGb, unit: 'GB' },
        ecpuPerSecond: { maximum: props.cacheMaxEcpuPerSecond },
      },
      snapshotRetentionLimit: 0, // 自動スナップショットは取らない
    });
    cache.applyRemovalPolicy(RemovalPolicy.DESTROY);

    // ------------------------------------------------------------
    // ③ DynamoDB: プレイヤー・試合結果・試合履歴・マッチングチケット
    // ------------------------------------------------------------
    const tableDefaults = {
      billingMode: dynamodb.BillingMode.PAY_PER_REQUEST, // 使った分だけ（オンデマンド）
      removalPolicy: RemovalPolicy.DESTROY,
    };
    const playersTable = new dynamodb.Table(this, 'PlayersTable', {
      ...tableDefaults,
      tableName: `${project}-players`,
      partitionKey: { name: 'playerId', type: dynamodb.AttributeType.STRING },
    });
    const matchesTable = new dynamodb.Table(this, 'MatchesTable', {
      ...tableDefaults,
      tableName: `${project}-matches`,
      partitionKey: { name: 'matchId', type: dynamodb.AttributeType.STRING },
    });
    const historyTable = new dynamodb.Table(this, 'HistoryTable', {
      ...tableDefaults,
      tableName: `${project}-history`,
      partitionKey: { name: 'playerId', type: dynamodb.AttributeType.STRING },
      sortKey: { name: 'playedAt', type: dynamodb.AttributeType.STRING }, // 「日時#試合ID」
    });
    const ticketsTable = new dynamodb.Table(this, 'TicketsTable', {
      ...tableDefaults,
      tableName: `${project}-tickets`,
      partitionKey: { name: 'ticketId', type: dynamodb.AttributeType.STRING },
      timeToLiveAttribute: 'expiresAt', // 古いチケットは自動で消える
    });

    // ------------------------------------------------------------
    // ④ Cognito ユーザープール: プレイヤーのサインアップ・サインイン
    // ------------------------------------------------------------
    const preSignUpFn = new lambda.Function(this, 'PreSignUpFunction', {
      functionName: `${project}-presignup`,
      runtime: lambda.Runtime.PYTHON_3_12,
      handler: 'presignup.handler',
      code: lambda.Code.fromAsset(lambdaDir),
      timeout: Duration.seconds(5),
      logGroup: logGroupFor('presignup'),
    });

    const userPool = new cognito.UserPool(this, 'PlayerPool', {
      userPoolName: `${project}-players`,
      selfSignUpEnabled: true,
      signInAliases: { username: true }, // メールアドレスは使わない（ゲスト的な簡易登録）
      signInCaseSensitive: false,
      passwordPolicy: { minLength: 12, requireSymbols: false },
      accountRecovery: cognito.AccountRecovery.NONE,
      lambdaTriggers: { preSignUp: preSignUpFn }, // 確認コードなしで登録を完了させる
      removalPolicy: RemovalPolicy.DESTROY,
    });
    const userPoolClient = userPool.addClient('GameClient', {
      userPoolClientName: `${project}-client`,
      authFlows: { userPassword: true }, // ターミナルのクライアントから ID とパスワードでサインイン
      generateSecret: false,
      idTokenValidity: Duration.hours(1),
    });

    // ------------------------------------------------------------
    // ⑤ GameLift Servers: Anywhere フリート（学生の PC がゲームサーバー）とキュー
    // ------------------------------------------------------------
    const location = new gamelift.CfnLocation(this, 'CustomLocation', {
      locationName: props.customLocationName,
    });

    const fleet = new gamelift.CfnFleet(this, 'AnywhereFleet', {
      name: `${project}-anywhere`,
      description: 'Star Pick game servers on student PCs (Anywhere)',
      computeType: 'ANYWHERE', // EC2 を借りない。自分の PC を「コンピュート」として登録する
      locations: [{ location: props.customLocationName }],
    });
    fleet.node.addDependency(location);

    // キュー: FlexMatch が作ったマッチを「どのフリートで開くか」を決める
    const queue = new gamelift.CfnGameSessionQueue(this, 'GameSessionQueue', {
      name: `${project}-queue`,
      timeoutInSeconds: props.queueTimeoutSeconds,
      destinations: [{ destinationArn: fleet.attrFleetArn }],
    });

    // ------------------------------------------------------------
    // ⑥ FlexMatch: ルールセット・通知用の SNS トピック・マッチメイキング設定
    // ------------------------------------------------------------
    // ルールセットは作成後に変更できない。版を名前に入れて、変えるたびに新しく作る
    const ruleSetBody = fs.readFileSync(path.join(__dirname, '..', props.ruleSetFile), 'utf8');
    JSON.parse(ruleSetBody); // JSON の書き間違いを synth の時点で見つける
    const ruleSet = new gamelift.CfnMatchmakingRuleSet(this, 'RuleSet', {
      name: `${project}-rules-v${props.ruleSetVersion}`,
      ruleSetBody,
    });

    const configName = `${project}-config`;
    const configArn = `arn:aws:gamelift:${Aws.REGION}:${Aws.ACCOUNT_ID}:matchmakingconfiguration/${configName}`;

    const matchTopic = new sns.Topic(this, 'MatchEventsTopic', {
      topicName: `${project}-match-events`, // FIFO ではなく標準トピック（公式の推奨）
    });
    // GameLift が、このマッチメイキング設定の通知だけを発行できるようにする
    matchTopic.addToResourcePolicy(
      new iam.PolicyStatement({
        sid: 'AllowGameLiftPublish',
        principals: [new iam.ServicePrincipal('gamelift.amazonaws.com')],
        actions: ['sns:Publish'],
        resources: [matchTopic.topicArn],
        conditions: { ArnLike: { 'aws:SourceArn': configArn } },
      }),
    );

    const mmConfig = new gamelift.CfnMatchmakingConfiguration(this, 'MatchmakingConfig', {
      name: configName,
      description: 'Star Pick 1v1 (rating based)',
      ruleSetName: ruleSet.name,
      flexMatchMode: 'WITH_QUEUE', // マッチができたら、キューでゲームセッションまで作る
      gameSessionQueueArns: [queue.attrArn],
      requestTimeoutSeconds: props.matchmakingTimeoutSeconds,
      acceptanceRequired: false, // 「このマッチで OK？」の確認はしない
      backfillMode: 'MANUAL', // 1 対 1 なので途中参加（バックフィル）はしない
      notificationTarget: matchTopic.topicArn,
      gameProperties: [{ key: 'game', value: 'starpick' }],
    });
    mmConfig.node.addDependency(ruleSet);
    mmConfig.node.addDependency(matchTopic);

    // ------------------------------------------------------------
    // ⑦ Lambda: マッチング・通知の処理・結果の記録・ランキング
    // ------------------------------------------------------------
    const commonEnv = {
      PLAYERS_TABLE: playersTable.tableName,
      MATCHES_TABLE: matchesTable.tableName,
      HISTORY_TABLE: historyTable.tableName,
      TICKETS_TABLE: ticketsTable.tableName,
    };

    // ⑦-a マッチング API（VPC の外。GameLift の API を呼ぶため）
    const matchmakingFn = new lambda.Function(this, 'MatchmakingFunction', {
      functionName: `${project}-matchmaking`,
      runtime: lambda.Runtime.PYTHON_3_12,
      handler: 'matchmaking.handler',
      code: lambda.Code.fromAsset(lambdaDir),
      timeout: Duration.seconds(10),
      memorySize: 256,
      environment: { ...commonEnv, MATCHMAKING_CONFIG: configName },
      logGroup: logGroupFor('matchmaking'),
    });
    playersTable.grantReadWriteData(matchmakingFn);
    ticketsTable.grantReadWriteData(matchmakingFn);
    matchmakingFn.addToRolePolicy(
      new iam.PolicyStatement({
        actions: ['gamelift:StartMatchmaking', 'gamelift:StopMatchmaking'],
        resources: ['*'], // この 2 つの操作は、リソースを指定した許可に対応していない
      }),
    );

    // ⑦-b マッチングの通知を受け取る（SNS → Lambda）
    const matchEventsFn = new lambda.Function(this, 'MatchEventsFunction', {
      functionName: `${project}-match-events`,
      runtime: lambda.Runtime.PYTHON_3_12,
      handler: 'match_events.handler',
      code: lambda.Code.fromAsset(lambdaDir),
      timeout: Duration.seconds(10),
      environment: commonEnv,
      logGroup: logGroupFor('match-events'),
    });
    ticketsTable.grantReadWriteData(matchEventsFn);
    matchTopic.addSubscription(new subs.LambdaSubscription(matchEventsFn));

    // ⑦-c 試合結果の記録（ゲームサーバー側から呼ぶ。VPC の中で Valkey と DynamoDB を使う）
    const vpcLambdaProps = {
      vpc,
      vpcSubnets: { subnetType: ec2.SubnetType.PRIVATE_ISOLATED },
      securityGroups: [lambdaSg],
    };
    const cacheEnv = {
      VALKEY_HOST: cache.attrEndpointAddress,
      VALKEY_PORT: cache.attrEndpointPort,
    };
    const reportResultFn = new lambda.Function(this, 'ReportResultFunction', {
      functionName: `${project}-report-result`,
      runtime: lambda.Runtime.PYTHON_3_12,
      handler: 'report_result.handler',
      code: lambda.Code.fromAsset(lambdaDir),
      timeout: Duration.seconds(15),
      memorySize: 256,
      environment: { ...commonEnv, ...cacheEnv },
      logGroup: logGroupFor('report-result'),
      ...vpcLambdaProps,
    });
    playersTable.grantReadWriteData(reportResultFn);
    matchesTable.grantReadWriteData(reportResultFn);
    historyTable.grantReadWriteData(reportResultFn);

    // ⑦-d ランキングと自分の成績（VPC の中）
    const leaderboardFn = new lambda.Function(this, 'LeaderboardFunction', {
      functionName: `${project}-leaderboard`,
      runtime: lambda.Runtime.PYTHON_3_12,
      handler: 'leaderboard.handler',
      code: lambda.Code.fromAsset(lambdaDir),
      timeout: Duration.seconds(10),
      memorySize: 256,
      environment: { ...commonEnv, ...cacheEnv },
      logGroup: logGroupFor('leaderboard'),
      ...vpcLambdaProps,
    });
    playersTable.grantReadData(leaderboardFn);
    historyTable.grantReadData(leaderboardFn);

    // ------------------------------------------------------------
    // ⑧ API Gateway (HTTP API) + Cognito の JWT 認可
    // ------------------------------------------------------------
    const authorizer = new HttpUserPoolAuthorizer('PlayerAuthorizer', userPool, {
      userPoolClients: [userPoolClient],
    });
    const httpApi = new apigwv2.HttpApi(this, 'GameApi', {
      apiName: `${project}-api`,
      corsPreflight: {
        allowOrigins: ['*'],
        allowMethods: [apigwv2.CorsHttpMethod.GET],
        allowHeaders: ['content-type', 'authorization'],
      },
    });
    const mmIntegration = new HttpLambdaIntegration('MatchmakingIntegration', matchmakingFn);
    const lbIntegration = new HttpLambdaIntegration('LeaderboardIntegration', leaderboardFn);
    // サインインしたプレイヤーだけが呼べる
    httpApi.addRoutes({ path: '/match', methods: [apigwv2.HttpMethod.POST], integration: mmIntegration, authorizer });
    httpApi.addRoutes({
      path: '/match/{ticketId}',
      methods: [apigwv2.HttpMethod.GET, apigwv2.HttpMethod.DELETE],
      integration: mmIntegration,
      authorizer,
    });
    httpApi.addRoutes({ path: '/me', methods: [apigwv2.HttpMethod.GET], integration: lbIntegration, authorizer });
    // ランキングは誰でも見られる（読み取りだけ）
    httpApi.addRoutes({ path: '/leaderboard', methods: [apigwv2.HttpMethod.GET], integration: lbIntegration });

    // ------------------------------------------------------------
    // ⑨ 出力: 次の章で使う値
    // ------------------------------------------------------------
    new CfnOutput(this, 'ApiUrl', { value: httpApi.apiEndpoint });
    new CfnOutput(this, 'UserPoolId', { value: userPool.userPoolId });
    new CfnOutput(this, 'UserPoolClientId', { value: userPoolClient.userPoolClientId });
    new CfnOutput(this, 'FleetId', { value: fleet.attrFleetId });
    new CfnOutput(this, 'CustomLocationName', { value: props.customLocationName });
    new CfnOutput(this, 'QueueName', { value: queue.name });
    new CfnOutput(this, 'MatchmakingConfigName', { value: configName });
    new CfnOutput(this, 'RuleSetName', { value: ruleSet.name });
    new CfnOutput(this, 'ReportResultFunctionName', { value: reportResultFn.functionName });
    new CfnOutput(this, 'PlayersTableName', { value: playersTable.tableName });
    new CfnOutput(this, 'MatchesTableName', { value: matchesTable.tableName });
    new CfnOutput(this, 'ValkeyEndpoint', { value: cache.attrEndpointAddress });
  }
}
