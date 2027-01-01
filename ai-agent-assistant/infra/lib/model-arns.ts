import { Stack } from 'aws-cdk-lib';

export interface ModelStatement {
  readonly sid: string;
  readonly resources: string[];
  readonly conditions?: Record<string, unknown>;
}

/** 「jp.」で始まる推論プロファイルが、実際に処理を行うリージョン */
const JP_REGIONS = ['ap-northeast-1', 'ap-northeast-3'];

/**
 * モデル ID から、呼び出しに要る IAM の許可を作る。
 *
 *   jp.xxx      日本の中（東京・大阪）で処理する推論プロファイル
 *   global.xxx  世界のどこかのリージョンで処理する推論プロファイル
 *   xxx         東京だけで処理するモデル
 */
export function modelArns(stack: Stack, modelId: string): ModelStatement[] {
  const { partition, region, account } = stack;
  const model = (r: string, id: string) => `arn:${partition}:bedrock:${r}::foundation-model/${id}`;
  const [prefix, ...rest] = modelId.split('.');
  if (prefix !== 'jp' && prefix !== 'global') {
    return [{ sid: 'InvokeModel', resources: [model(region, modelId)] }];
  }

  const baseId = rest.join('.');
  const profile = `arn:${partition}:bedrock:${region}:${account}:inference-profile/${modelId}`;
  // プロファイルを通したときだけ、行き先のリージョンのモデルを呼べるようにする
  const viaProfile = { StringEquals: { 'bedrock:InferenceProfileArn': profile } };
  const statements: ModelStatement[] = [{ sid: 'InvokeProfile', resources: [profile] }];
  if (prefix === 'jp') {
    statements.push({ sid: 'InvokeModelInJapan', resources: JP_REGIONS.map((r) => model(r, baseId)), conditions: viaProfile });
  } else {
    statements.push({ sid: 'InvokeModelHere', resources: [model(region, baseId)], conditions: viaProfile });
    statements.push({
      sid: 'InvokeModelGlobal',
      resources: [model('', baseId)], // 世界共通の書き方。リージョンの欄が空になる
      conditions: { StringEquals: { 'aws:RequestedRegion': 'unspecified', 'bedrock:InferenceProfileArn': profile } },
    });
  }
  return statements;
}
