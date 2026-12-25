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
  /** できたイメージを入れる ECR のリポジトリ */
  readonly repository: ecr.Repository;
  /** お品書きの季節（Dockerfile の ARG SEASON） */
  readonly season: string;
}

/**
 * ④ イメージのビルドを AWS 側で行う（自分の PC に Docker は要らない）
 *
 * app/ フォルダを S3 に送り、CodeBuild が docker build → ECR へ push する。
 * カスタムリソース（Lambda）が、cdk deploy の途中でビルドを始めて、終わるまで待つ。
 * app/ の中身か季節が変わると、タグが変わり、次の cdk deploy でもう一度ビルドされる。
 */
export class ImageBuild extends Construct {
  /** できあがるイメージのタグ（app/ の中身から決まる） */
  readonly imageTag: string;
  /** ビルドが終わったことを表すリソース。サービスはこれを待ってから作る */
  readonly done: CustomResource;

  constructor(scope: Construct, id: string, props: ImageBuildProps) {
    super(scope, id);

    // ④-1 app/ フォルダを zip にして S3 に送る（送り先は cdk bootstrap で作ったバケット）
    const source = new s3assets.Asset(this, 'AppSource', {
      path: path.join(__dirname, '..', '..', 'app'),
      exclude: ['**/__pycache__', '**/*.pyc', '.venv'],
    });
    this.imageTag = `${source.assetHash.slice(0, 12)}-${props.season}`;

    // ④-2 CodeBuild: docker build → docker push（03 章で手で打ったコマンドと同じ）
    const project = new codebuild.Project(this, 'Project', {
      projectName: `${props.namePrefix}-image-build`,
      description: 'Build the Mamezo web image and push it to ECR',
      source: codebuild.Source.s3({ bucket: source.bucket, path: source.s3ObjectKey }),
      environment: {
        buildImage: codebuild.LinuxBuildImage.AMAZON_LINUX_2023_5, // x86_64
        computeType: codebuild.ComputeType.SMALL,
        privileged: true, // docker build を動かすために必要
      },
      environmentVariables: {
        REPOSITORY_NAME: { value: props.repository.repositoryName },
        REPOSITORY_URI: { value: props.repository.repositoryUri },
        IMAGE_TAG: { value: this.imageTag },
        SEASON: { value: props.season },
      },
      buildSpec: codebuild.BuildSpec.fromObject({
        version: '0.2',
        env: { shell: 'bash' },
        phases: {
          build: {
            commands: [
              // 同じタグのイメージがもうあれば、何もしない（タグは上書き禁止にしているため）
              [
                'if aws ecr describe-images --repository-name "$REPOSITORY_NAME" --image-ids imageTag="$IMAGE_TAG" > /dev/null 2>&1; then',
                '  echo "イメージ $IMAGE_TAG はもうあります"',
                'else',
                '  aws ecr get-login-password | docker login --username AWS --password-stdin "${REPOSITORY_URI%%/*}" &&',
                '  docker build --build-arg APP_VERSION="$IMAGE_TAG" --build-arg SEASON="$SEASON" -t "$REPOSITORY_URI:$IMAGE_TAG" . &&',
                '  docker push "$REPOSITORY_URI:$IMAGE_TAG"',
                'fi',
              ].join('\n'),
            ],
          },
        },
      }),
      logging: {
        cloudWatch: {
          logGroup: new logs.LogGroup(this, 'BuildLogs', {
            logGroupName: `/aws/codebuild/${props.namePrefix}-image-build`,
            retention: logs.RetentionDays.ONE_WEEK,
            removalPolicy: RemovalPolicy.DESTROY,
          }),
        },
      },
      timeout: Duration.minutes(15),
    });
    props.repository.grantPullPush(project);
    props.repository.grant(project, 'ecr:DescribeImages');

    // ④-3 ビルドを始める Lambda と、終わったか確かめる Lambda
    const code = lambda.Code.fromAsset(path.join(__dirname, '..', '..', 'lambda', 'image_build'));
    const fnLogs = new logs.LogGroup(this, 'FnLogs', {
      logGroupName: `/aws/lambda/${props.namePrefix}-image-build`,
      retention: logs.RetentionDays.ONE_WEEK,
      removalPolicy: RemovalPolicy.DESTROY,
    });
    const makeFn = (fnId: string, handler: string, action: string) => {
      const fn = new lambda.Function(this, fnId, {
        functionName: `${props.namePrefix}-image-build-${fnId.toLowerCase()}`,
        runtime: lambda.Runtime.PYTHON_3_12,
        handler: `app.${handler}`,
        code,
        timeout: Duration.minutes(1),
        logGroup: fnLogs,
      });
      fn.addToRolePolicy(new iam.PolicyStatement({ actions: [action], resources: [project.projectArn] }));
      return fn;
    };
    const provider = new cr.Provider(this, 'Provider', {
      onEventHandler: makeFn('Start', 'on_event', 'codebuild:StartBuild'),
      isCompleteHandler: makeFn('Check', 'is_complete', 'codebuild:BatchGetBuilds'),
      queryInterval: Duration.seconds(15),
      totalTimeout: Duration.minutes(20),
      logGroup: new logs.LogGroup(this, 'ProviderLogs', {
        logGroupName: `/aws/lambda/${props.namePrefix}-image-build-provider`,
        retention: logs.RetentionDays.ONE_WEEK,
        removalPolicy: RemovalPolicy.DESTROY,
      }),
      disableWaiterStateMachineLogging: true,
    });

    // ④-4 cdk deploy の途中でビルドを動かし、終わるまで待つ。ImageTag が変わると、もう一度動く
    this.done = new CustomResource(this, 'Run', {
      serviceToken: provider.serviceToken,
      resourceType: 'Custom::ImageBuild',
      properties: { ProjectName: project.projectName, ImageTag: this.imageTag },
    });
    this.done.node.addDependency(project); // 権限（ECR への push など）ができてから始める
  }
}
