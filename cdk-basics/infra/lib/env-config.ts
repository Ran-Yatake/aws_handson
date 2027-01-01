import * as logs from 'aws-cdk-lib/aws-logs';

// ① 環境ごとに変えるものを、1 つの型にまとめる
export interface EnvConfig {
  /** 画面に出す環境の名前（半角の英数字） */
  readonly stageLabel: string;
  /** true にすると、表とバケットを消えないように守る */
  readonly protectData: boolean;
  readonly memorySize: number;
  readonly logRetention: logs.RetentionDays;
  /** 1 秒あたりに受け付けるリクエストの数 */
  readonly rateLimit: number;
}

// ② 開発用：すぐ作れて、すぐ消せる
export const devConfig: EnvConfig = {
  stageLabel: 'dev',
  protectData: false,
  memorySize: 256,
  logRetention: logs.RetentionDays.ONE_WEEK,
  rateLimit: 10,
};

// ③ 本番用：データを守る。ログは長く残す
export const prodConfig: EnvConfig = {
  stageLabel: 'prod',
  protectData: true,
  memorySize: 512,
  logRetention: logs.RetentionDays.ONE_MONTH,
  rateLimit: 50,
};
