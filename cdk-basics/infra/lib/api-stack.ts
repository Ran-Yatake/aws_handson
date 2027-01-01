import * as cdk from 'aws-cdk-lib';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
import * as s3 from 'aws-cdk-lib/aws-s3';
import { Construct } from 'constructs';
import { BookApi } from './book-api';
import { EnvConfig } from './env-config';

export interface ApiStackProps extends cdk.StackProps {
  readonly config: EnvConfig;
  readonly table: dynamodb.TableV2;
  readonly covers: s3.Bucket;
}

/** 状態を持たないもの（いつでも作り直せるもの）のスタック */
export class ApiStack extends cdk.Stack {
  constructor(scope: Construct, id: string, props: ApiStackProps) {
    super(scope, id, props);

    // ① 06 章で作った部品を、設定だけ変えて使い回す
    const bookApi = new BookApi(this, 'BookApi', {
      table: props.table,
      covers: props.covers,
      stageLabel: props.config.stageLabel,
      memorySize: props.config.memorySize,
      logRetention: props.config.logRetention,
      rateLimit: props.config.rateLimit,
    });

    new cdk.CfnOutput(this, 'ApiUrl', { value: bookApi.url });
    new cdk.CfnOutput(this, 'FunctionName', { value: bookApi.handler.functionName });
  }
}
