import * as path from 'path';
import { CustomResource, Duration, RemovalPolicy } from 'aws-cdk-lib';
import { Construct } from 'constructs';
import * as codebuild from 'aws-cdk-lib/aws-codebuild';
import * as ecr from 'aws-cdk-lib/aws-ecr';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as s3assets from 'aws-cdk-lib/aws-s3-assets';
import * as cr from 'aws-cdk-lib/custom-resources';

export interface ImageBuildProps {
  /** リソース名の頭に付ける名前 */
  readonly namePrefix: string;
  /** アプリのフォルダ（Dockerfile と buildspec.yml がある） */
  readonly appDir: string;
}

/**
 * ④ アプリのイメージを、cdk deploy の途中で CodeBuild に作らせる
 *
 * - app/ フォルダを zip にして S3 に置き（CDK のアセット。Docker は使わない）、
 *   CodeBuild がそれを材料に docker build → ECR へ push する。
 * - イメージのタグは、app/ の中身から計算したハッシュ。app/ を書き換えて cdk deploy すると、
 *   タグが変わるので、もう一度ビルドが走り、ECS のタスク定義も新しいイメージに変わる。
 * - 学生の PC に Docker は要らない。
 */
export class ImageBuild extends Construct {
  /** ビルドしたイメージの URI（例: xxxxxxxxxxxx.dkr.ecr.ap-northeast-1.amazonaws.com/chaos-drill-app:1a2b3c4d5e6f） */
  readonly imageUri: string;
  /** ビルドしたイメージのタグ（app/ の中身のハッシュの先頭 12 文字） */
  readonly imageTag: string;
  readonly repository: ecr.Repository;
  readonly project: codebuild.Project;

  constructor(scope: Construct, id: string, props: ImageBuildProps) {
    super(scope, id);
    const p = props.namePrefix;

    // イメージの置き場所
    this.repository = new ecr.Repository(this, 'Repo', {
      repositoryName: `${p}-app`,
      imageScanOnPush: true,
      lifecycleRules: [{ description: '新しい 5 個だけ残す', maxImageCount: 5 }],
      emptyOnDelete: true, // 学習用: cdk destroy でイメージごと消す
      removalPolicy: RemovalPolicy.DESTROY,
    });

    // app/ フォルダを S3 に置く（Docker 不要のアセット）
    const source = new s3assets.Asset(this, 'Source', {
      path: props.appDir,
      exclude: ['.venv', '**/__pycache__', '**/*.pyc'],
    });
    const imageTag = source.assetHash.slice(0, 12);

    const buildLogs = new logs.LogGroup(this, 'BuildLogs', {
      logGroupName: `/aws/codebuild/${p}-image`,
      retention: logs.RetentionDays.ONE_WEEK,
      removalPolicy: RemovalPolicy.DESTROY,
    });
    this.project = new codebuild.Project(this, 'Project', {
      projectName: `${p}-image`,
      description: 'Build the app image from the S3 asset and push it to ECR',
      source: codebuild.Source.s3({ bucket: source.bucket, path: source.s3ObjectKey }),
      environment: {
        buildImage: codebuild.LinuxBuildImage.AMAZON_LINUX_2023_5, // x86_64（Fargate のタスクと同じ）
        computeType: codebuild.ComputeType.SMALL,
        privileged: true, // docker build を動かすために必要
      },
      environmentVariables: {
        REPOSITORY_URI: { value: this.repository.repositoryUri },
      },
      buildSpec: codebuild.BuildSpec.fromSourceFilename('buildspec.yml'),
      logging: { cloudWatch: { logGroup: buildLogs } },
      timeout: Duration.minutes(20),
    });
    this.repository.grantPullPush(this.project);
    source.grantRead(this.project);

    // ビルドを始める Lambda と、終わったかを確かめる Lambda（lambda/image_build/app.py）
    const code = lambda.Code.fromAsset(path.join(__dirname, '..', '..', 'lambda', 'image_build'));
    const fnLogs = new logs.LogGroup(this, 'FnLogs', {
      logGroupName: `/aws/lambda/${p}-image-build`,
      retention: logs.RetentionDays.ONE_WEEK,
      removalPolicy: RemovalPolicy.DESTROY,
    });
    const onEvent = new lambda.Function(this, 'StartFn', {
      functionName: `${p}-image-build-start`,
      runtime: lambda.Runtime.PYTHON_3_12,
      handler: 'app.on_event',
      code,
      timeout: Duration.minutes(1),
      logGroup: fnLogs,
    });
    onEvent.addToRolePolicy(new iam.PolicyStatement({ actions: ['codebuild:StartBuild'], resources: [this.project.projectArn] }));
    const isComplete = new lambda.Function(this, 'CheckFn', {
      functionName: `${p}-image-build-check`,
      runtime: lambda.Runtime.PYTHON_3_12,
      handler: 'app.is_complete',
      code,
      timeout: Duration.minutes(1),
      logGroup: fnLogs,
    });
    isComplete.addToRolePolicy(new iam.PolicyStatement({ actions: ['codebuild:BatchGetBuilds'], resources: [this.project.projectArn] }));

    // CDK の Provider が、終わるまで 30 秒ごとに isComplete を呼ぶ（最大 30 分）
    const provider = new cr.Provider(this, 'Provider', {
      onEventHandler: onEvent,
      isCompleteHandler: isComplete,
      queryInterval: Duration.seconds(30),
      totalTimeout: Duration.minutes(30),
      logGroup: new logs.LogGroup(this, 'ProviderLogs', {
        logGroupName: `/aws/lambda/${p}-image-build-provider`,
        retention: logs.RetentionDays.ONE_WEEK,
        removalPolicy: RemovalPolicy.DESTROY,
      }),
      disableWaiterStateMachineLogging: true,
    });

    const resource = new CustomResource(this, 'Resource', {
      serviceToken: provider.serviceToken,
      resourceType: 'Custom::ImageBuild',
      properties: {
        ProjectName: this.project.projectName,
        ImageTag: imageTag, // app/ が変わるとタグが変わり、もう一度ビルドされる
        RepositoryUri: this.repository.repositoryUri,
      },
    });
    // CodeBuild の権限（ECR への push・S3 の読み込み）ができてから始める
    resource.node.addDependency(this.project);

    this.imageUri = resource.getAttString('ImageUri');
    this.imageTag = resource.getAttString('ImageTag');
  }
}
