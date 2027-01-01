#!/usr/bin/env node
import 'source-map-support/register';
import { App } from 'aws-cdk-lib';
import { ClusterStack } from '../lib/cluster-stack';
import { ImageStack } from '../lib/image-stack';

const app = new App();
const ctx = (key: string) => app.node.tryGetContext(key);

// アカウント ID はコードに書かない（デプロイ時に、使っている認証情報のアカウントが入る）
const env = {
  account: process.env.CDK_DEFAULT_ACCOUNT,
  region: String(ctx('region') ?? 'ap-northeast-1'),
};

// 1 つ目：イメージの置き場（02 章でデプロイ。時間課金なし）
new ImageStack(app, 'EksBasicsImageStack', {
  env,
  description: 'ECR repository for the eks-basics hands-on (for learning)',
});

// 2 つ目：VPC と EKS クラスター（03 章でデプロイ。★ 作った瞬間から時間課金）
new ClusterStack(app, 'EksBasicsClusterStack', {
  env,
  availabilityZones: ctx('availabilityZones') ?? ['ap-northeast-1a', 'ap-northeast-1c'],
  description: 'VPC and EKS Auto Mode cluster for the eks-basics hands-on (for learning)',
});
