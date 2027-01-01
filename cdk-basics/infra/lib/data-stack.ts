import * as path from 'path';
import * as cdk from 'aws-cdk-lib';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as s3 from 'aws-cdk-lib/aws-s3';
import * as s3deploy from 'aws-cdk-lib/aws-s3-deployment';
import { Construct } from 'constructs';
import { EnvConfig } from './env-config';

const COVERS_DIR = path.join(__dirname, '../assets/covers');

export interface DataStackProps extends cdk.StackProps {
  readonly config: EnvConfig;
}

/** 状態（データ）を持つものだけを集めたスタック */
export class DataStack extends cdk.Stack {
  // ① ほかのスタックに渡すもの
  public readonly table: dynamodb.TableV2;
  public readonly covers: s3.Bucket;

  constructor(scope: Construct, id: string, props: DataStackProps) {
    super(scope, id, props);

    // ② 守る環境では残し（RETAIN）、守らない環境では一緒に消す（DESTROY）
    const { protectData } = props.config;
    const removalPolicy = protectData ? cdk.RemovalPolicy.RETAIN : cdk.RemovalPolicy.DESTROY;

    this.covers = new s3.Bucket(this, 'Covers', {
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      enforceSSL: true,
      removalPolicy,
      autoDeleteObjects: !protectData,
    });

    this.table = new dynamodb.TableV2(this, 'Books', {
      partitionKey: { name: 'bookId', type: dynamodb.AttributeType.STRING },
      billing: dynamodb.Billing.onDemand(),
      removalPolicy,
      // ③ 守る環境だけ：35 日前までの好きな時点に戻せるようにし、うっかり削除も止める
      pointInTimeRecoverySpecification: { pointInTimeRecoveryEnabled: protectData },
      deletionProtection: protectData,
    });

    new s3deploy.BucketDeployment(this, 'UploadCovers', {
      sources: [s3deploy.Source.asset(COVERS_DIR)],
      destinationBucket: this.covers,
      logGroup: new logs.LogGroup(this, 'UploadCoversLogs', {
        retention: props.config.logRetention,
        removalPolicy: cdk.RemovalPolicy.DESTROY,
      }),
    });

    new cdk.CfnOutput(this, 'CoversBucketName', { value: this.covers.bucketName });
    new cdk.CfnOutput(this, 'BooksTableName', { value: this.table.tableName });
  }
}
