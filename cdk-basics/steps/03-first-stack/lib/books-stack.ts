import * as cdk from 'aws-cdk-lib';
import * as s3 from 'aws-cdk-lib/aws-s3';
import { Construct } from 'constructs';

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

    // ② デプロイの後に画面へ出す値
    new cdk.CfnOutput(this, 'CoversBucketName', { value: covers.bucketName });
  }
}
