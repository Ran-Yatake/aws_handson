import * as cdk from 'aws-cdk-lib';
import { Construct } from 'constructs';
import { ApiStack } from './api-stack';
import { DataStack } from './data-stack';
import { EnvConfig } from './env-config';

export interface BooksStageProps extends cdk.StageProps {
  readonly config: EnvConfig;
}

/** 1 つの環境（開発用、本番用など）に必要なスタックの、ひとそろい */
export class BooksStage extends cdk.Stage {
  constructor(scope: Construct, id: string, props: BooksStageProps) {
    super(scope, id, props);

    // ① 先にデータのスタック。守る環境では、スタックごと消せないようにする
    const data = new DataStack(this, 'Data', {
      config: props.config,
      terminationProtection: props.config.protectData,
      description: 'CDK basics: data (table and bucket)',
    });

    // ② 次に API のスタック。データのスタックの表とバケットを、そのまま渡す
    new ApiStack(this, 'Api', {
      config: props.config,
      table: data.table,
      covers: data.covers,
      description: 'CDK basics: API',
    });

    // ③ タグは Stage の境目を越えないので、App ではなく、ここで付ける
    cdk.Tags.of(this).add('Project', 'cdk-basics');
    cdk.Tags.of(this).add('Environment', props.config.stageLabel);
  }
}
