import { Aws } from 'aws-cdk-lib';

/** 名前の先頭とタグに使う、この教材の名前 */
export const PROJECT = 's3-storage-management';

// S3 のバケット名は世界で一意。アカウント ID を入れて、ほかの人とぶつからないようにする。
// Aws.ACCOUNT_ID は「デプロイするときに決まる値」なので、synth に認証情報はいらない。
// 2 つのスタックが同じ式から名前を作るので、リージョンをまたぐ値の受け渡しもいらない。
export const MAIN_BUCKET_NAME = `namioto-photo-cdk-${Aws.ACCOUNT_ID}`;
export const REPLICA_BUCKET_NAME = `namioto-photo-cdk-replica-${Aws.ACCOUNT_ID}`;
