import * as path from 'path';
import { CfnOutput, Duration, RemovalPolicy, Stack, StackProps, Tags } from 'aws-cdk-lib';
import { Construct } from 'constructs';
import * as apigwv2 from 'aws-cdk-lib/aws-apigatewayv2';
import { HttpLambdaIntegration } from 'aws-cdk-lib/aws-apigatewayv2-integrations';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import * as logs from 'aws-cdk-lib/aws-logs';

export interface ServerlessApiBasicsStackProps extends StackProps {
  /** クラブの名前（Lambda の環境変数 CLUB_NAME） */
  readonly clubName: string;
  /** CORS で許可するオリジン（例: http://localhost:8000） */
  readonly allowedOrigins: string[];
  /** Lambda のメモリ（MB） */
  readonly lambdaMemoryMb: number;
  /** Lambda のタイムアウト（秒） */
  readonly lambdaTimeoutSeconds: number;
  /** ステージのスロットリング：1 秒あたりの平均のリクエスト数 */
  readonly throttleRateLimit: number;
  /** ステージのスロットリング：瞬間的に受け付ける最大のリクエスト数 */
  readonly throttleBurstLimit: number;
}

export class ServerlessApiBasicsStack extends Stack {
  constructor(scope: Construct, id: string, props: ServerlessApiBasicsStackProps) {
    super(scope, id, props);

    // ------------------------------------------------------------
    // ① 共通の設定：名前の先頭とタグ
    // ------------------------------------------------------------
    const project = 'serverless-api-basics';
    // このスタックが作るものすべてに Project=serverless-api-basics を付ける（後片付けの確認に使う）
    Tags.of(this).add('Project', project);

    // ------------------------------------------------------------
    // ② DynamoDB テーブル：パーティションキーは noticeId（文字列）、オンデマンド
    // ------------------------------------------------------------
    const table = new dynamodb.TableV2(this, 'NoticesTable', {
      tableName: `${project}-notices`,
      partitionKey: { name: 'noticeId', type: dynamodb.AttributeType.STRING },
      billing: dynamodb.Billing.onDemand(), // 使った読み書きの回数だけ課金（キャパシティの見積もり不要）
      removalPolicy: RemovalPolicy.DESTROY, // 学習用: cdk destroy でデータごと消す（本番は RETAIN）
    });

    // ------------------------------------------------------------
    // ③ ロググループ：1 週間で消える。cdk destroy で一緒に消える
    // ------------------------------------------------------------
    // コンソール編では Lambda が自動で作った（保存期間は「無期限」）。CDK では自分で作って期間を決める
    const logGroup = new logs.LogGroup(this, 'NoticesApiLogs', {
      logGroupName: `/aws/lambda/${project}-notices-api`,
      retention: logs.RetentionDays.ONE_WEEK,
      removalPolicy: RemovalPolicy.DESTROY,
    });

    // ------------------------------------------------------------
    // ④ 実行ロール：Lambda が「引き受ける」ロール。ログを書く権限 + テーブルの読み書き（必要な操作だけ）
    // ------------------------------------------------------------
    const role = new iam.Role(this, 'NoticesApiRole', {
      roleName: `${project}-notices-api-role`,
      assumedBy: new iam.ServicePrincipal('lambda.amazonaws.com'), // 信頼ポリシー：Lambda が使える
      description: 'Execution role for the notices API function',
      managedPolicies: [
        // CloudWatch Logs にログを書く権限（コンソールで自動作成されるロールと同じ役割）
        iam.ManagedPolicy.fromAwsManagedPolicyName('service-role/AWSLambdaBasicExecutionRole'),
      ],
    });
    // 04 章で付けたインラインポリシー sorairo-notices-dynamodb と同じ 4 つの操作だけを、このテーブルにだけ許可する
    role.addToPolicy(new iam.PolicyStatement({
      sid: 'NoticesTableReadWrite',
      actions: ['dynamodb:Scan', 'dynamodb:GetItem', 'dynamodb:PutItem', 'dynamodb:DeleteItem'],
      resources: [table.tableArn],
    }));

    // ------------------------------------------------------------
    // ⑤ Lambda 関数：コンソール編と同じ lambda_function.py をデプロイする
    // ------------------------------------------------------------
    const fn = new lambda.Function(this, 'NoticesApiFn', {
      functionName: `${project}-notices-api`,
      runtime: lambda.Runtime.PYTHON_3_13,
      architecture: lambda.Architecture.X86_64,
      code: lambda.Code.fromAsset(path.join(__dirname, '..', '..', 'lambda', 'notices')),
      handler: 'lambda_function.lambda_handler', // ファイル名.関数名
      memorySize: props.lambdaMemoryMb,
      timeout: Duration.seconds(props.lambdaTimeoutSeconds),
      role,
      logGroup,
      environment: {
        TABLE_NAME: table.tableName,
        MAX_NOTICES: '50',
        CLUB_NAME: props.clubName,
      },
      description: 'Sorairo Club notice board API (list / post / delete)',
      // ★ 予約済み同時実行数（reservedConcurrentExecutions）は付けない。
      //    新しいアカウントは同時実行数の上限が小さく、予約するとデプロイに失敗することがあるため（06 章）
    });

    // ------------------------------------------------------------
    // ⑥ HTTP API：CORS（どのオリジンの画面から呼んでよいか）を API Gateway で設定する
    // ------------------------------------------------------------
    const httpApi = new apigwv2.HttpApi(this, 'HttpApi', {
      apiName: `${project}-api`,
      description: 'Sorairo Club notice board API (no auth, for learning)',
      createDefaultStage: false, // ステージは ⑧ で、スロットリング付きで作る
      corsPreflight: {
        allowOrigins: props.allowedOrigins,
        allowMethods: [
          apigwv2.CorsHttpMethod.GET,
          apigwv2.CorsHttpMethod.POST,
          apigwv2.CorsHttpMethod.DELETE,
        ],
        allowHeaders: ['content-type'],
        maxAge: Duration.minutes(10), // プリフライト（OPTIONS）の結果をブラウザが覚えておく時間
      },
    });

    // ------------------------------------------------------------
    // ⑦ ルートと統合：3 つのルートを、同じ Lambda 関数につなぐ
    // ------------------------------------------------------------
    // HttpLambdaIntegration は、API Gateway から関数を呼ぶ許可（リソースベースのポリシー）も自動で付ける
    const integration = new HttpLambdaIntegration('NoticesIntegration', fn, {
      payloadFormatVersion: apigwv2.PayloadFormatVersion.VERSION_2_0,
    });
    httpApi.addRoutes({ path: '/notices', methods: [apigwv2.HttpMethod.GET], integration });
    httpApi.addRoutes({ path: '/notices', methods: [apigwv2.HttpMethod.POST], integration });
    httpApi.addRoutes({ path: '/notices/{noticeId}', methods: [apigwv2.HttpMethod.DELETE], integration });

    // ------------------------------------------------------------
    // ⑧ ステージ：$default（URL にステージ名が付かない）・自動デプロイ・スロットリング
    // ------------------------------------------------------------
    // 認証のない公開 API なので、たくさん呼ばれても費用が増えすぎないように上限を付ける
    const stage = new apigwv2.HttpStage(this, 'DefaultStage', {
      httpApi,
      stageName: '$default',
      autoDeploy: true,
      throttle: { rateLimit: props.throttleRateLimit, burstLimit: props.throttleBurstLimit },
    });

    // ------------------------------------------------------------
    // ⑨ 出力：API の URL・テーブル名・関数名
    // ------------------------------------------------------------
    new CfnOutput(this, 'ApiUrl', { value: stage.url });
    new CfnOutput(this, 'NoticesUrl', { value: `${stage.url}notices` });
    new CfnOutput(this, 'TableName', { value: table.tableName });
    new CfnOutput(this, 'FunctionName', { value: fn.functionName });
    new CfnOutput(this, 'LogGroupName', { value: logGroup.logGroupName });
  }
}
