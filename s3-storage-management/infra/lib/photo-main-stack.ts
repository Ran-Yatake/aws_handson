import { CfnOutput, Duration, RemovalPolicy, Stack, StackProps, Tags } from 'aws-cdk-lib';
import * as s3 from 'aws-cdk-lib/aws-s3';
import * as s3n from 'aws-cdk-lib/aws-s3-notifications';
import * as sqs from 'aws-cdk-lib/aws-sqs';
import { Construct } from 'constructs';
import { MAIN_BUCKET_NAME, PROJECT, REPLICA_BUCKET_NAME } from './names';

export interface PhotoMainStackProps extends StackProps {
  readonly originalsToIaDays: number;
  readonly originalsToDeepArchiveDays: number;
  readonly deliveriesExpireDays: number;
  readonly noncurrentExpireDays: number;
}

/** 東京リージョン：写真を保管するメインのバケット */
export class PhotoMainStack extends Stack {
  constructor(scope: Construct, id: string, props: PhotoMainStackProps) {
    super(scope, id, props);
    Tags.of(this).add('Project', PROJECT);

    // ③ 送信先：大阪のバケットを「名前で」参照する（作るのは S3StorageReplicaStack）
    const replica = s3.Bucket.fromBucketName(this, 'Replica', REPLICA_BUCKET_NAME);

    // ④ メインのバケット（03・04 章）
    const bucket = new s3.Bucket(this, 'PhotoBucket', {
      bucketName: MAIN_BUCKET_NAME,
      versioned: true,
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      encryption: s3.BucketEncryption.S3_MANAGED, // SSE-S3
      enforceSSL: true,

      // ⑤ ライフサイクルルール（04 章）
      lifecycleRules: [
        {
          id: 'originals-archive',
          prefix: 'originals/',
          transitions: [
            { storageClass: s3.StorageClass.INFREQUENT_ACCESS, transitionAfter: Duration.days(props.originalsToIaDays) },
            { storageClass: s3.StorageClass.DEEP_ARCHIVE, transitionAfter: Duration.days(props.originalsToDeepArchiveDays) },
          ],
        },
        {
          id: 'deliveries-expire',
          prefix: 'deliveries/',
          expiration: Duration.days(props.deliveriesExpireDays),
        },
        {
          id: 'cleanup-old-versions',
          noncurrentVersionExpiration: Duration.days(props.noncurrentExpireDays),
          expiredObjectDeleteMarker: true,
          abortIncompleteMultipartUploadAfter: Duration.days(7),
        },
      ],

      // ⑥ クロスリージョンレプリケーション（05 章）。IAM ロールは CDK が自動で作る
      replicationRules: [
        {
          id: 'to-osaka',
          destination: replica,
          priority: 1,
          deleteMarkerReplication: false, // 既定と同じ：削除マーカーは複製しない
        },
      ],

      // ⑦ 学習用：cdk destroy で、中身（全バージョンと削除マーカー）ごと消す
      removalPolicy: RemovalPolicy.DESTROY,
      autoDeleteObjects: true,
    });

    // ⑧ イベント通知（06 章）：uploads/ に写真（.png）が届いたら、SQS に知らせる
    const uploadQueue = new sqs.Queue(this, 'UploadQueue', {
      queueName: `${PROJECT}-upload-queue`,
      encryption: sqs.QueueEncryption.SQS_MANAGED,
      receiveMessageWaitTime: Duration.seconds(20),
      retentionPeriod: Duration.days(4),
      enforceSSL: true,
      removalPolicy: RemovalPolicy.DESTROY,
    });
    bucket.addEventNotification(
      s3.EventType.OBJECT_CREATED,
      new s3n.SqsDestination(uploadQueue),
      { prefix: 'uploads/', suffix: '.png' },
    );

    // ⑨ 出力
    new CfnOutput(this, 'PhotoBucketName', { value: bucket.bucketName });
    new CfnOutput(this, 'UploadQueueName', { value: uploadQueue.queueName });
  }
}
