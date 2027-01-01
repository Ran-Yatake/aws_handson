#!/usr/bin/env node
// ⚠️ 受講者のみなさんへ：問い合わせを解決し終わるまで、infra/ の中は開かないでください。
import 'source-map-support/register';
import { App, Tags } from 'aws-cdk-lib';
import { currentSettings } from '../lib/settings';
import { SCENARIOS } from '../lib/scenarios';

const app = new App({ analyticsReporting: false });

// 例: npx cdk deploy -c scenario=4        （省略すると cdk.json の値。いちばん安い 3 番）
//     npx cdk deploy -c scenario=final    （07 章の総合問題）
const ctx = (key: string) => String(app.node.tryGetContext(key) ?? '').trim();

const id = ctx('scenario').replace(/^0+(?=\d)/, '');
const create = SCENARIOS[id];
if (!create) {
  throw new Error(`scenario には 1〜10 か final を指定してください（いまの値: "${id}"）`);
}

const stackName = id === 'final' ? 'NagisaDrillFinal' : `NagisaDrill${id.padStart(2, '0')}`;
const stack = create(app, stackName, currentSettings(ctx('fixed') === 'true'), {
  // アカウント ID は書かない（デプロイ時に、使っている認証情報のアカウントが使われる）
  env: { region: ctx('region') || 'ap-northeast-1' },
  description: 'Nagisa Support training environment (for learning)',
});
Tags.of(stack).add('Project', 'troubleshooting-drill');
