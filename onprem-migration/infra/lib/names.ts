import { Stack } from 'aws-cdk-lib';

/** 添付ファイルのバケットの名前。スタックどうしを参照でつながないために、決まった形で組み立てる */
export const filesBucketName = (stack: Stack): string => `onprem-migration-files-${stack.account}-${stack.region}`;
