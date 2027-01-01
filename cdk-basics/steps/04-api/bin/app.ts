#!/usr/bin/env node
import 'source-map-support/register';
import * as cdk from 'aws-cdk-lib';
import { BooksStack } from '../lib/books-stack';

// ① App：いちばん外側の入れ物。コード全体で 1 つだけ作ります
const app = new cdk.App();

// ② Stack：CloudFormation のスタック 1 つ分。2 番目の引数がスタックの名前になります
new BooksStack(app, 'MikazukiBooks', {
  // ③ どのアカウントの、どのリージョンに作るか。アカウントは、いまの CLI の認証情報から決まります
  env: { account: process.env.CDK_DEFAULT_ACCOUNT, region: 'ap-northeast-1' },
  description: 'CDK basics: book recommendation API',
});

// ④ 全部のリソースに同じタグを付けます（後片付けのときに探しやすくなります）
cdk.Tags.of(app).add('Project', 'cdk-basics');
