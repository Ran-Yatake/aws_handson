import * as path from 'path';
import { CfnOutput, Duration, RemovalPolicy, Stack, StackProps, Tags } from 'aws-cdk-lib';
import { Construct } from 'constructs';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import * as lambdaEventSources from 'aws-cdk-lib/aws-lambda-event-sources';
import * as logs from 'aws-cdk-lib/aws-logs';

export interface DynamodbBasicsStackProps extends StackProps {
  /** ポイントインタイムリカバリで戻れる日数（1〜35） */
  readonly pitrDays: number;
}

export class DynamodbBasicsStack extends Stack {
  constructor(scope: Construct, id: string, props: DynamodbBasicsStackProps) {
    super(scope, id, props);

    // ------------------------------------------------------------
    // ① 共通の設定：名前の先頭とタグ
    // ------------------------------------------------------------
    const project = 'dynamodb-basics';
    Tags.of(this).add('Project', project);

    // ------------------------------------------------------------
    // ② 注文テーブル：キーとキャパシティーモード
    // ------------------------------------------------------------
    const orders = new dynamodb.TableV2(this, 'Orders', {
      tableName: `${project}-orders`,
      partitionKey: { name: 'customerId', type: dynamodb.AttributeType.STRING }, // だれの
      sortKey: { name: 'orderId', type: dynamodb.AttributeType.STRING }, // どの注文（先頭が日付）
      billing: dynamodb.Billing.onDemand(), // 使った読み書きの分だけ課金

      // ③ LSI：同じお客さんの中で、金額の順に並べる（テーブルを作るときにしか作れない）
      localSecondaryIndexes: [{
        indexName: 'customerId-amount-index',
        sortKey: { name: 'amount', type: dynamodb.AttributeType.NUMBER },
        projectionType: dynamodb.ProjectionType.ALL,
      }],

      // ④ GSI：状態ごとに、古い注文から並べる（あとから足せる）
      globalSecondaryIndexes: [{
        indexName: 'status-orderId-index',
        partitionKey: { name: 'status', type: dynamodb.AttributeType.STRING },
        sortKey: { name: 'orderId', type: dynamodb.AttributeType.STRING },
        projectionType: dynamodb.ProjectionType.INCLUDE,
        nonKeyAttributes: ['amount'], // 一覧の画面に必要な属性だけをコピーする
      }],

      // ⑤ TTL・ストリーム・PITR
      timeToLiveAttribute: 'expiresAt', // Unix エポック秒の数値
      dynamoStream: dynamodb.StreamViewType.NEW_AND_OLD_IMAGES, // 変更の前と後の両方を流す
      pointInTimeRecoverySpecification: {
        pointInTimeRecoveryEnabled: true,
        recoveryPeriodInDays: props.pitrDays,
      },

      removalPolicy: RemovalPolicy.DESTROY, // 学習用：cdk destroy で消す（本番は RETAIN と削除保護）
    });

    // ------------------------------------------------------------
    // ⑥ 商品テーブル：パーティションキーだけ
    // ------------------------------------------------------------
    const products = new dynamodb.TableV2(this, 'Products', {
      tableName: `${project}-products`,
      partitionKey: { name: 'productId', type: dynamodb.AttributeType.STRING },
      billing: dynamodb.Billing.onDemand(),
      removalPolicy: RemovalPolicy.DESTROY,
    });

    // ------------------------------------------------------------
    // ⑦ ストリームを受け取る Lambda 関数
    // ------------------------------------------------------------
    const functionName = `${project}-order-stream`;
    const logGroup = new logs.LogGroup(this, 'OrderStreamLogs', {
      logGroupName: `/aws/lambda/${functionName}`,
      retention: logs.RetentionDays.ONE_WEEK,
      removalPolicy: RemovalPolicy.DESTROY,
    });
    const orderStream = new lambda.Function(this, 'OrderStream', {
      functionName,
      runtime: lambda.Runtime.PYTHON_3_12,
      handler: 'app.handler',
      code: lambda.Code.fromAsset(path.join(__dirname, '..', '..', 'lambda', 'order_stream')),
      timeout: Duration.seconds(10),
      memorySize: 128,
      logGroup,
    });

    // ------------------------------------------------------------
    // ⑧ トリガー（イベントソースマッピング）：Lambda がストリームを読みに行く
    // ------------------------------------------------------------
    // ストリームを読む権限（dynamodb:GetRecords など）は、CDK が実行ロールに自動で足す
    orderStream.addEventSource(new lambdaEventSources.DynamoEventSource(orders, {
      startingPosition: lambda.StartingPosition.TRIM_HORIZON, // 残っているいちばん古い記録から
      batchSize: 10,
      retryAttempts: 3, // 既定は「期限が切れるまで何度でも」。1 件の失敗で止まり続けないように
      reportBatchItemFailures: true, // 失敗した場所から後ろだけをやり直す
    }));

    // ------------------------------------------------------------
    // ⑨ 出力：動作確認に使う名前とコマンド
    // ------------------------------------------------------------
    new CfnOutput(this, 'OrdersTableName', { value: orders.tableName });
    new CfnOutput(this, 'LoadCommand', {
      value: `python load_orders.py --table ${project}-orders --products-table ${project}-products`,
    });
    new CfnOutput(this, 'CompareCommand', { value: `python compare_query_scan.py --table ${project}-orders` });
    new CfnOutput(this, 'ProductsTableArn', { value: products.tableArn });
  }
}
