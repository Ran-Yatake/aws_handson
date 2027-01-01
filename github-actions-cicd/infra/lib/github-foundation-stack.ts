import {
  Annotations,
  BootstraplessSynthesizer,
  CfnOutput,
  Duration,
  Stack,
  StackProps,
  Tags,
} from 'aws-cdk-lib';
import { Construct } from 'constructs';
import * as iam from 'aws-cdk-lib/aws-iam';

export interface GithubFoundationStackProps extends StackProps {
  /** GitHub のユーザー名（または Organization 名） */
  readonly githubOwner: string;
  /** その番号の ID（名前を変えても、変わらない） */
  readonly githubOwnerId: string;
  /** リポジトリ名 */
  readonly githubRepo: string;
  /** リポジトリの番号の ID */
  readonly githubRepoId: string;
  /** アカウントに GitHub の OIDC プロバイダーが、もうあるときは false */
  readonly createOidcProvider: boolean;
}

/** 環境ごとの設定。qualifier は、CDK のブートストラップを環境ごとに分けるための目印（英数字 10 文字まで） */
const ENVIRONMENTS = [
  { name: 'staging', qualifier: 'kjstg', label: 'Staging' },
  { name: 'production', qualifier: 'kjprd', label: 'Production' },
] as const;

/** GitHub が発行するトークンの発行者（https:// を除いたもの） */
const ISSUER = 'token.actions.githubusercontent.com';

export class GithubFoundationStack extends Stack {
  constructor(scope: Construct, id: string, props: GithubFoundationStackProps) {
    // このスタックは IAM だけでアセットがないので、ブートストラップなしでデプロイできる
    super(scope, id, { ...props, synthesizer: new BootstraplessSynthesizer() });

    Tags.of(this).add('Project', 'github-actions-cicd');

    // ------------------------------------------------------------
    // ① 入力の確認：だれのリポジトリを信頼するか
    // ------------------------------------------------------------
    for (const [key, value] of Object.entries({
      githubOwnerId: props.githubOwnerId,
      githubRepoId: props.githubRepoId,
    })) {
      if (!/^\d+$/.test(value)) throw new Error(`${key} は数字だけで書いてください: ${value}`);
    }
    for (const [key, value] of Object.entries({ githubOwner: props.githubOwner, githubRepo: props.githubRepo })) {
      // ★ * や ? が入ると、ほかの人のリポジトリまで信頼してしまうので、使える文字を決めておく
      if (!/^[A-Za-z0-9._-]+$/.test(value)) throw new Error(`${key} に使えない文字があります: ${value}`);
    }
    if (props.githubOwnerId === '0' || props.githubRepoId === '0') {
      // ID が 0 のユーザーやリポジトリはないので、このままデプロイしても、だれもロールを使えない
      Annotations.of(this).addWarningV2(
        'github-actions-cicd:placeholder',
        'cdk.json の githubOwner / githubOwnerId / githubRepo / githubRepoId を、自分のリポジトリの値に変えてください（04 章）',
      );
    }

    // ------------------------------------------------------------
    // ② OIDC プロバイダー：「GitHub が発行したトークンを受け付ける」という登録
    // ------------------------------------------------------------
    // ★ 1 つのアカウントに、同じ URL のプロバイダーは 1 つだけ。もうあるときは参照だけする
    const provider: iam.IOidcProvider = props.createOidcProvider
      ? new iam.OidcProviderNative(this, 'GithubOidcProvider', {
          url: `https://${ISSUER}`,
          clientIds: ['sts.amazonaws.com'], // トークンの aud（宛先）として認める値
        })
      : iam.OidcProviderNative.fromOidcProviderArn(
          this,
          'GithubOidcProvider',
          `arn:${this.partition}:iam::${this.account}:oidc-provider/${ISSUER}`,
        );

    // ------------------------------------------------------------
    // ③ 信頼ポリシーの材料：sub の前半（リポジトリの部分）
    // ------------------------------------------------------------
    // 2026-07-15 より後に作ったリポジトリは、名前のうしろに「@番号」が付く形になる
    const subPrefix = `repo:${props.githubOwner}@${props.githubOwnerId}/${props.githubRepo}@${props.githubRepoId}`;

    const githubPrincipal = (subSuffix: string, extra: Record<string, string> = {}) =>
      new iam.OpenIdConnectPrincipal(provider, {
        StringEquals: {
          // ★ StringLike と * は使わない。1 文字でも違えば引き受けられない
          [`${ISSUER}:aud`]: 'sts.amazonaws.com',
          [`${ISSUER}:sub`]: `${subPrefix}:${subSuffix}`,
          ...extra,
        },
      });

    // ------------------------------------------------------------
    // ④ プルリクエスト用のロール：いまのテンプレートを読むことだけができる
    // ------------------------------------------------------------
    const stackArn = (name: string) =>
      this.formatArn({ service: 'cloudformation', resource: 'stack', resourceName: `KujiraShop-${name}/*` });

    const diffRole = new iam.Role(this, 'DiffRole', {
      roleName: 'kujira-gha-diff',
      description: 'GitHub Actions (pull_request): read deployed templates only',
      assumedBy: githubPrincipal('pull_request'),
      maxSessionDuration: Duration.hours(1),
    });
    diffRole.addToPrincipalPolicy(
      new iam.PolicyStatement({
        actions: ['cloudformation:GetTemplate'],
        resources: ENVIRONMENTS.map((e) => stackArn(e.name)),
      }),
    );

    new CfnOutput(this, 'DiffRoleName', { value: diffRole.roleName });

    for (const env of ENVIRONMENTS) {
      // ----------------------------------------------------------
      // ⑤ デプロイ用のロール：CDK のブートストラップのロールを引き受けることだけができる
      // ----------------------------------------------------------
      const deployRole = new iam.Role(this, `${env.label}DeployRole`, {
        roleName: `kujira-gha-${env.name}`,
        description: `GitHub Actions (environment ${env.name}): may only assume the CDK bootstrap roles`,
        assumedBy: githubPrincipal(`environment:${env.name}`, {
          // environment を使うと sub からブランチ名が消えるので、ref でもう一度しぼる
          [`${ISSUER}:ref`]: 'refs/heads/main',
        }),
        maxSessionDuration: Duration.hours(1),
      });
      deployRole.addToPrincipalPolicy(
        new iam.PolicyStatement({
          sid: 'AssumeCdkBootstrapRoles',
          actions: ['sts:AssumeRole'],
          resources: ['deploy-role', 'file-publishing-role'].map((role) =>
            this.formatArn({
              service: 'iam',
              region: '',
              resource: 'role',
              resourceName: `cdk-${env.qualifier}-${role}-${this.account}-${this.region}`,
            }),
          ),
        }),
      );

      // ----------------------------------------------------------
      // ⑥ CloudFormation が使う権限（ブートストラップのときに渡すポリシー）
      // ----------------------------------------------------------
      const execPolicy = this.createExecPolicy(env.name, env.label, env.qualifier);

      // ----------------------------------------------------------
      // ⑦ 出力：次に打つコマンド
      // ----------------------------------------------------------
      new CfnOutput(this, `${env.label}DeployRoleName`, { value: deployRole.roleName });
      new CfnOutput(this, `${env.label}BootstrapCommand`, {
        description: `Run this in the infra folder to bootstrap ${env.name}`,
        value: [
          'npx cdk bootstrap',
          `aws://${this.account}/${this.region}`,
          `--qualifier ${env.qualifier}`,
          `--toolkit-stack-name CDKToolkit-${env.qualifier}`,
          `--cloudformation-execution-policies ${execPolicy.managedPolicyArn}`,
        ].join(' '),
      });
    }
  }

  /** お店のスタック（KujiraShop-<環境>）を作るのに必要な分だけの権限 */
  private createExecPolicy(envName: string, label: string, qualifier: string): iam.ManagedPolicy {
    const { account, region, partition } = this;
    const stackPrefix = `KujiraShop-${envName}-`; // CloudFormation が自動で付ける名前の先頭
    const functionPrefix = `kujira-shop-${envName}-`; // 自分で付けた名前の先頭

    return new iam.ManagedPolicy(this, `${label}ExecPolicy`, {
      managedPolicyName: `kujira-cfn-exec-${envName}`,
      description: `CloudFormation execution permissions for KujiraShop-${envName}`,
      statements: [
        new iam.PolicyStatement({
          sid: 'SiteBucket',
          actions: ['s3:*'],
          resources: [
            `arn:${partition}:s3:::${stackPrefix.toLowerCase()}*`, // バケット名は小文字になる
          ],
        }),
        new iam.PolicyStatement({
          sid: 'ReadCdkAssets',
          actions: ['s3:GetObject', 's3:GetObjectVersion'],
          resources: [`arn:${partition}:s3:::cdk-${qualifier}-assets-${account}-${region}/*`],
        }),
        new iam.PolicyStatement({
          sid: 'ReadBootstrapVersion',
          actions: ['ssm:GetParameters'],
          resources: [`arn:${partition}:ssm:${region}:${account}:parameter/cdk-bootstrap/${qualifier}/*`],
        }),
        new iam.PolicyStatement({
          sid: 'Functions',
          actions: ['lambda:*'],
          resources: [
            `arn:${partition}:lambda:${region}:${account}:function:${stackPrefix}*`,
            `arn:${partition}:lambda:${region}:${account}:function:${functionPrefix}*`,
            `arn:${partition}:lambda:${region}:${account}:layer:*`, // サイトを配る Lambda が使うレイヤー
          ],
        }),
        new iam.PolicyStatement({
          sid: 'Logs',
          actions: ['logs:*'],
          resources: [`arn:${partition}:logs:${region}:${account}:log-group:*`],
        }),
        new iam.PolicyStatement({
          sid: 'Cdn',
          actions: ['cloudfront:*'], // ディストリビューションの ID は作るまで分からないので、名前ではしぼれない
          resources: ['*'],
        }),
        new iam.PolicyStatement({
          sid: 'RolesOfThisStackOnly',
          actions: [
            'iam:CreateRole',
            'iam:DeleteRole',
            'iam:GetRole',
            'iam:UpdateRole',
            'iam:UpdateRoleDescription',
            'iam:UpdateAssumeRolePolicy',
            'iam:PassRole',
            'iam:TagRole',
            'iam:UntagRole',
            'iam:ListRoleTags',
            'iam:ListRolePolicies',
            'iam:ListAttachedRolePolicies',
            'iam:GetRolePolicy',
            'iam:PutRolePolicy',
            'iam:DeleteRolePolicy',
            'iam:AttachRolePolicy',
            'iam:DetachRolePolicy',
          ],
          resources: [`arn:${partition}:iam::${account}:role/${stackPrefix}*`],
        }),
      ],
    });
  }
}
