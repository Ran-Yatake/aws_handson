#!/usr/bin/env node
import 'source-map-support/register';
import { App } from 'aws-cdk-lib';
import { CONNECT_MODES, ConnectMode, VpcConnectivityStack } from '../lib/vpc-connectivity-stack';

const app = new App();

// 設定は cdk.json の "context" で変えられる（例: npx cdk deploy -c mode=tgw）
const ctx = (key: string) => app.node.tryGetContext(key);
const bool = (key: string, def: boolean): boolean => {
  const value = ctx(key);
  if (value === undefined) return def;
  const text = String(value).toLowerCase();
  if (text !== 'true' && text !== 'false') {
    throw new Error(`${key} は true か false で指定してください（指定された値: ${value}）`);
  }
  return text === 'true';
};

const mode = String(ctx('mode') ?? 'peering');
if (!CONNECT_MODES.includes(mode as ConnectMode)) {
  throw new Error(`mode は ${CONNECT_MODES.join(' / ')} のどれかにしてください（指定された値: ${mode}）`);
}

const region = String(ctx('region') ?? 'ap-northeast-1');
// アカウント ID はコードに書かない（デプロイ時に、使っている認証情報のアカウントが入る）
const account = process.env.CDK_DEFAULT_ACCOUNT;

new VpcConnectivityStack(app, 'VpcConnectivityStack', {
  mode: mode as ConnectMode,
  fullMesh: bool('fullMesh', false),
  isolateStores: bool('isolateStores', true),
  availabilityZone: String(ctx('availabilityZone') ?? `${region}a`),
  env: { account, region },
  description: 'Akatsuki Bussan: connect VPCs with peering / Transit Gateway / PrivateLink (beginner hands-on, for learning)',
});
