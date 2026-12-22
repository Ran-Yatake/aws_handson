import * as path from 'path';
import { CfnOutput, Duration, RemovalPolicy, Stack, StackProps, Tags } from 'aws-cdk-lib';
import { Construct } from 'constructs';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import * as lambdaEventSources from 'aws-cdk-lib/aws-lambda-event-sources';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as sns from 'aws-cdk-lib/aws-sns';
import * as subs from 'aws-cdk-lib/aws-sns-subscriptions';
import * as sqs from 'aws-cdk-lib/aws-sqs';

export interface SqsSnsDecouplingStackProps extends StackProps {
  /** 高額注文の通知を受け取るメールアドレス。空なら、メールの購読は作らない */
  readonly notifyEmail: string;
  /** この金額（円）以上の注文だけをメールで通知する */
  readonly highValueAmount: number;
  /** true なら、比べるための FIFO キューも作る（04 章の実験用） */
  readonly createFifoQueue: boolean;
}

export class SqsSnsDecouplingStack extends Stack {
  constructor(scope: Construct, id: string, props: SqsSnsDecouplingStackProps) {
    super(scope, id, props);

    // ------------------------------------------------------------
    // ① 共通の設定：名前の先頭とタグ
    // ------------------------------------------------------------
    const project = 'sqs-sns-decoupling';
    Tags.of(this).add('Project', project);

    // ------------------------------------------------------------
    // ② デッドレターキュー（DLQ）：何度やっても処理できなかった注文の「保留棚」
    // ------------------------------------------------------------
    const stockDlq = new sqs.Queue(this, 'StockDlq', {
      queueName: `${project}-stock-dlq`,
      // 標準キューでは、DLQ に移っても「最初にキューに入った時刻」から保持期間を数える。
      // だから DLQ の保持期間は、元のキュー（4 日）より長くしておく（最大 14 日）
      retentionPeriod: Duration.days(14),
      removalPolicy: RemovalPolicy.DESTROY,
    });

    // ------------------------------------------------------------
    // ③ 在庫引当のキュー（標準キュー）
    // ------------------------------------------------------------
    const stockQueue = new sqs.Queue(this, 'StockQueue', {
      queueName: `${project}-stock-queue`,
      visibilityTimeout: Duration.seconds(60), // Lambda のタイムアウト（10 秒）の 6 倍
      receiveMessageWaitTime: Duration.seconds(20), // ロングポーリング
      retentionPeriod: Duration.days(4), // 既定と同じ（1 分〜14 日）
      encryption: sqs.QueueEncryption.SQS_MANAGED, // SSE-SQS（新しいキューの既定）
      deadLetterQueue: { queue: stockDlq, maxReceiveCount: 3 }, // 3 回受信しても消えなければ DLQ へ
      removalPolicy: RemovalPolicy.DESTROY,
    });

    // ------------------------------------------------------------
    // ④ 在庫引当の Lambda 関数（キューのコンシューマー）
    // ------------------------------------------------------------
    const workerName = `${project}-stock-worker`;
    const workerLogs = new logs.LogGroup(this, 'StockWorkerLogs', {
      logGroupName: `/aws/lambda/${workerName}`,
      retention: logs.RetentionDays.ONE_WEEK,
      removalPolicy: RemovalPolicy.DESTROY,
    });
    const worker = new lambda.Function(this, 'StockWorker', {
      functionName: workerName,
      runtime: lambda.Runtime.PYTHON_3_12,
      handler: 'app.handler',
      code: lambda.Code.fromAsset(path.join(__dirname, '..', '..', 'lambda', 'stock_worker')),
      timeout: Duration.seconds(10),
      memorySize: 128,
      environment: {
        FAIL_BOOK_IDS: 'BK-999', // わざと失敗させる本
        FAILURE_MODE: 'partial', // 失敗したメッセージだけを返す
      },
      logGroup: workerLogs,
    });

    // ------------------------------------------------------------
    // ⑤ トリガー（イベントソースマッピング）：Lambda がキューをポーリングする
    // ------------------------------------------------------------
    // 受信・削除の権限（sqs:ReceiveMessage など）は、CDK が実行ロールに自動で足す
    worker.addEventSource(new lambdaEventSources.SqsEventSource(stockQueue, {
      batchSize: 10, // 1 回の呼び出しで受け取る最大数
      reportBatchItemFailures: true, // 部分バッチ応答（失敗したものだけをキューに戻す）
      maxConcurrency: 2, // 同時に動く関数の数の上限（2〜1000）
    }));

    // ------------------------------------------------------------
    // ⑥ メール通知係・ポイント係のキュー（この教材では PC のスクリプトで受け取る）
    // ------------------------------------------------------------
    const queueDefaults = {
      visibilityTimeout: Duration.seconds(30),
      receiveMessageWaitTime: Duration.seconds(20),
      removalPolicy: RemovalPolicy.DESTROY,
    };
    const mailQueue = new sqs.Queue(this, 'MailQueue', { queueName: `${project}-mail-queue`, ...queueDefaults });
    const pointsQueue = new sqs.Queue(this, 'PointsQueue', { queueName: `${project}-points-queue`, ...queueDefaults });

    // ------------------------------------------------------------
    // ⑦ SNS トピックとファンアウト（1 回の発行 → 3 つのキューへ）
    // ------------------------------------------------------------
    const topic = new sns.Topic(this, 'OrderEvents', {
      topicName: `${project}-order-events`,
      displayName: 'Shioridou orders',
    });
    // SqsSubscription は、SNS から送ってよいというキューのアクセスポリシーも自動で作る
    topic.addSubscription(new subs.SqsSubscription(stockQueue, { rawMessageDelivery: true }));
    topic.addSubscription(new subs.SqsSubscription(mailQueue, { rawMessageDelivery: true }));
    topic.addSubscription(new subs.SqsSubscription(pointsQueue, {
      rawMessageDelivery: true,
      // メッセージフィルタリング：会員（member=true）の注文だけを受け取る
      filterPolicy: {
        member: sns.SubscriptionFilter.stringFilter({ allowlist: ['true'] }),
      },
    }));

    // ------------------------------------------------------------
    // ⑧ 高額注文のメール通知（notifyEmail を指定したときだけ）
    // ------------------------------------------------------------
    if (props.notifyEmail) {
      topic.addSubscription(new subs.EmailSubscription(props.notifyEmail, {
        filterPolicy: {
          amount: sns.SubscriptionFilter.numericFilter({ greaterThanOrEqualTo: props.highValueAmount }),
        },
      }));
    }

    // （任意）比べるための FIFO キュー
    if (props.createFifoQueue) {
      const fifo = new sqs.Queue(this, 'TestFifo', {
        queueName: `${project}-test.fifo`, // FIFO キューの名前は .fifo で終わる
        fifo: true,
        contentBasedDeduplication: true, // 本文が同じなら重複とみなす（5 分間）
        removalPolicy: RemovalPolicy.DESTROY,
      });
      new CfnOutput(this, 'FifoQueueName', { value: fifo.queueName });
    }

    // ------------------------------------------------------------
    // ⑨ 出力：動作確認に使う名前とコマンド
    // ------------------------------------------------------------
    new CfnOutput(this, 'TopicArn', { value: topic.topicArn });
    new CfnOutput(this, 'StockQueueUrl', { value: stockQueue.queueUrl });
    new CfnOutput(this, 'SendToTopicCommand', {
      value: `python send_orders.py --topic ${project}-order-events --count 10 --fail 1`,
    });
    new CfnOutput(this, 'QueueStatusCommand', {
      value: `python queue_status.py --prefix ${project}`,
    });
  }
}
