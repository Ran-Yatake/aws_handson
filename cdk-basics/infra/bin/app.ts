#!/usr/bin/env node
import 'source-map-support/register';
import * as cdk from 'aws-cdk-lib';
import { BooksStage } from '../lib/books-stage';
import { devConfig, prodConfig } from '../lib/env-config';

const app = new cdk.App();

// ① デプロイ先。学習では同じアカウントにするが、本番の現場ではアカウントを分ける
const env = { account: process.env.CDK_DEFAULT_ACCOUNT, region: 'ap-northeast-1' };

// ② 同じ設計図から、設定だけを変えて 2 つの環境を作る
new BooksStage(app, 'MikazukiDev', { env, config: devConfig });
new BooksStage(app, 'MikazukiProd', { env, config: prodConfig });
