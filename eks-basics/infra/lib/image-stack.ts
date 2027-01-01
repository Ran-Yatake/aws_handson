import { CfnOutput, RemovalPolicy, Stack, StackProps, Tags } from 'aws-cdk-lib';
import * as ecr from 'aws-cdk-lib/aws-ecr';
import { Construct } from 'constructs';

/** コンテナイメージの置き場。クラスターより先に作り、課金が始まる前にイメージを準備する。 */
export class ImageStack extends Stack {
  constructor(scope: Construct, id: string, props: StackProps) {
    super(scope, id, props);
    Tags.of(this).add('Project', 'eks-basics');

    const repository = new ecr.Repository(this, 'Repository', {
      repositoryName: 'eks-basics-web',
      imageTagMutability: ecr.TagMutability.IMMUTABLE, // 同じタグ（v1 など）を上書きできなくする
      imageScanOnPush: true,
      lifecycleRules: [{ maxImageCount: 10, description: 'keep the latest 10 images' }],
      removalPolicy: RemovalPolicy.DESTROY,
      emptyOnDelete: true, // 学習用：スタックを消すとき、中のイメージごと消す
    });

    new CfnOutput(this, 'RepositoryUri', { value: repository.repositoryUri });
  }
}
