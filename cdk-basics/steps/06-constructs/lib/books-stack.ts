import * as path from 'path';
import * as cdk from 'aws-cdk-lib';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as s3 from 'aws-cdk-lib/aws-s3';
import * as s3deploy from 'aws-cdk-lib/aws-s3-deployment';
import { Construct } from 'constructs';
import { BookApi } from './book-api';

// アセット（一緒に送るファイル）の場所
const COVERS_DIR = path.join(__dirname, '../../../infra/assets/covers');

export class BooksStack extends cdk.Stack {
  constructor(scope: Construct, id: string, props?: cdk.StackProps) {
    super(scope, id, props);

    // ① 本の表紙を入れるバケット（非公開）
    const covers = new s3.Bucket(this, 'Covers', {
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      enforceSSL: true,
      removalPolicy: cdk.RemovalPolicy.DESTROY,
      autoDeleteObjects: true,
    });

    // ② 本のデータを入れる表
    const table = new dynamodb.TableV2(this, 'Books', {
      partitionKey: { name: 'bookId', type: dynamodb.AttributeType.STRING },
      billing: dynamodb.Billing.onDemand(),
      removalPolicy: cdk.RemovalPolicy.DESTROY,
    });

    // ③ 手元の表紙の画像を、デプロイのたびにバケットへ送る
    new s3deploy.BucketDeployment(this, 'UploadCovers', {
      sources: [s3deploy.Source.asset(COVERS_DIR)],
      destinationBucket: covers,
      logGroup: new logs.LogGroup(this, 'UploadCoversLogs', {
        retention: logs.RetentionDays.ONE_WEEK,
        removalPolicy: cdk.RemovalPolicy.DESTROY,
      }),
    });

    // ④〜⑥ Lambda・ログ・HTTP API は、自作の部品にまとめた
    const bookApi = new BookApi(this, 'BookApi', { table, covers, stageLabel: 'practice' });

    // ⑦ デプロイの後に画面へ出す値
    new cdk.CfnOutput(this, 'CoversBucketName', { value: covers.bucketName });
    new cdk.CfnOutput(this, 'BooksTableName', { value: table.tableName });
    new cdk.CfnOutput(this, 'ApiUrl', { value: bookApi.url });
  }
}
