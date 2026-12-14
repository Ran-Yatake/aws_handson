import * as path from 'path';
import { CustomResource, Duration, RemovalPolicy } from 'aws-cdk-lib';
import { Construct } from 'constructs';
import * as codebuild from 'aws-cdk-lib/aws-codebuild';
import * as codecommit from 'aws-cdk-lib/aws-codecommit';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as cr from 'aws-cdk-lib/custom-resources';

export interface FirstImageProps {
  /** リソース名の頭に付ける名前 */
  readonly namePrefix: string;
  /** イメージを作る CodeBuild のプロジェクト（パイプラインと同じもの） */
  readonly project: codebuild.IProject;
  /** アプリのソースのリポジトリ */
  readonly repository: codecommit.IRepository;
  readonly branch: string;
}

/**
 * ⑦ 初回のイメージ（鶏と卵の問題を解く）
 *
 * ECS のサービスを作るには、ECR にイメージが必要。でも、イメージを作るパイプラインは、
 * サービスがないとデプロイ先がない。そこで、cdk deploy の途中で CodeBuild を 1 回だけ動かし、
 * できたイメージのタグを、タスク定義に渡す。学生の PC に Docker は要らない。
 */
export class FirstImage extends Construct {
  /** 初回のビルドで作ったイメージのタグ（例: 1a2b3c4-b1） */
  readonly imageTag: string;
  /** 初回のビルドで作ったイメージの URI */
  readonly imageUri: string;

  constructor(scope: Construct, id: string, props: FirstImageProps) {
    super(scope, id);

    const code = lambda.Code.fromAsset(path.join(__dirname, '..', '..', 'lambda', 'seed_build'));
    const fnLogs = new logs.LogGroup(this, 'Logs', {
      logGroupName: `/aws/lambda/${props.namePrefix}-first-image`,
      retention: logs.RetentionDays.ONE_WEEK,
      removalPolicy: RemovalPolicy.DESTROY,
    });

    // ビルドを始める Lambda
    const onEvent = new lambda.Function(this, 'StartFn', {
      functionName: `${props.namePrefix}-first-image-start`,
      runtime: lambda.Runtime.PYTHON_3_12,
      architecture: lambda.Architecture.ARM_64,
      handler: 'app.on_event',
      code,
      timeout: Duration.minutes(1),
      logGroup: fnLogs,
    });
    onEvent.addToRolePolicy(
      new iam.PolicyStatement({ actions: ['codebuild:StartBuild'], resources: [props.project.projectArn] }),
    );

    // ビルドが終わったかを確かめる Lambda
    const isComplete = new lambda.Function(this, 'CheckFn', {
      functionName: `${props.namePrefix}-first-image-check`,
      runtime: lambda.Runtime.PYTHON_3_12,
      architecture: lambda.Architecture.ARM_64,
      handler: 'app.is_complete',
      code,
      timeout: Duration.minutes(1),
      logGroup: fnLogs,
    });
    isComplete.addToRolePolicy(
      new iam.PolicyStatement({ actions: ['codebuild:BatchGetBuilds'], resources: [props.project.projectArn] }),
    );

    // CDK の Provider が、終わるまで 30 秒ごとに isComplete を呼んでくれる（最大 30 分）
    const provider = new cr.Provider(this, 'Provider', {
      onEventHandler: onEvent,
      isCompleteHandler: isComplete,
      queryInterval: Duration.seconds(30),
      totalTimeout: Duration.minutes(30),
      logGroup: new logs.LogGroup(this, 'ProviderLogs', {
        logGroupName: `/aws/lambda/${props.namePrefix}-first-image-provider`,
        retention: logs.RetentionDays.ONE_WEEK,
        removalPolicy: RemovalPolicy.DESTROY,
      }),
      disableWaiterStateMachineLogging: true,
    });

    const resource = new CustomResource(this, 'Resource', {
      serviceToken: provider.serviceToken,
      resourceType: 'Custom::FirstImage',
      properties: {
        ProjectName: props.project.projectName,
        RepositoryCloneUrl: props.repository.repositoryCloneUrlHttp,
        Branch: props.branch,
      },
    });
    // CodeBuild の権限（ECR への push・CodeCommit からの読み込み）ができてから始める
    // （リポジトリは RepositoryCloneUrl を参照しているので、先にできている）
    resource.node.addDependency(props.project);

    this.imageTag = resource.getAttString('ImageTag');
    this.imageUri = resource.getAttString('ImageUri');
  }
}
