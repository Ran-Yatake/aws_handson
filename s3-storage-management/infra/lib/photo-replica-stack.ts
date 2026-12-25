import { CfnOutput, Duration, RemovalPolicy, Stack, StackProps, Tags } from 'aws-cdk-lib';
import * as s3 from 'aws-cdk-lib/aws-s3';
import { Construct } from 'constructs';
import { PROJECT, REPLICA_BUCKET_NAME } from './names';

export interface PhotoReplicaStackProps extends StackProps {
  readonly noncurrentExpireDays: number;
}

/** 大阪リージョン：複製（レプリカ）を受け取るバケット */
export class PhotoReplicaStack extends Stack {
  constructor(scope: Construct, id: string, props: PhotoReplicaStackProps) {
    super(scope, id, props);
    Tags.of(this).add('Project', PROJECT);

    // ② レプリカ側のバケット（05 章）
    const replica = new s3.Bucket(this, 'ReplicaBucket', {
      bucketName: REPLICA_BUCKET_NAME,
      versioned: true, // レプリケーションには、両方のバケットのバージョニングが必要
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      encryption: s3.BucketEncryption.S3_MANAGED,
      enforceSSL: true,
      // ライフサイクルルールは複製されないので、レプリカ側にも自分で書く
      lifecycleRules: [
        {
          id: 'cleanup-replica',
          noncurrentVersionExpiration: Duration.days(props.noncurrentExpireDays),
          expiredObjectDeleteMarker: true,
          abortIncompleteMultipartUploadAfter: Duration.days(7),
        },
      ],
      // 学習用：cdk destroy で、中身（全バージョンと削除マーカー）ごと消す
      removalPolicy: RemovalPolicy.DESTROY,
      autoDeleteObjects: true,
    });

    new CfnOutput(this, 'ReplicaBucketName', { value: replica.bucketName });
  }
}
