import { CfnOutput, Duration, RemovalPolicy, Stack, StackProps } from 'aws-cdk-lib';
import * as apigwv2 from 'aws-cdk-lib/aws-apigatewayv2';
import { HttpUserPoolAuthorizer } from 'aws-cdk-lib/aws-apigatewayv2-authorizers';
import { HttpLambdaIntegration } from 'aws-cdk-lib/aws-apigatewayv2-integrations';
import * as bedrock from 'aws-cdk-lib/aws-bedrock';
import * as agentcore from 'aws-cdk-lib/aws-bedrockagentcore';
import * as cognito from 'aws-cdk-lib/aws-cognito';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import * as logs from 'aws-cdk-lib/aws-logs';
import { Construct } from 'constructs';
import { modelArns } from './model-arns';
import { pythonBundle } from './python-bundle';

const PREFIX = 'ai-agent-assistant';

export interface AiAgentAssistantProps extends StackProps {
  readonly modelId: string;
  readonly promptVersion: string;
  readonly dailyTokens: number;
}

export class AiAgentAssistantStack extends Stack {
  constructor(scope: Construct, id: string, props: AiAgentAssistantProps) {
    super(scope, id, props);

    // ① 表：業務のデータ（部屋・予約の枠・備品）、承認待ち、使ったトークン
    const table = (name: string, pk: string, more: Partial<dynamodb.TablePropsV2> = {}) =>
      new dynamodb.TableV2(this, name, {
        tableName: `${PREFIX}-${name.toLowerCase()}`,
        partitionKey: { name: pk, type: dynamodb.AttributeType.STRING },
        billing: dynamodb.Billing.onDemand(),
        removalPolicy: RemovalPolicy.DESTROY, // 学習用。本番では RETAIN にする
        ...more,
      });
    const data = table('Data', 'pk', {
      sortKey: { name: 'sk', type: dynamodb.AttributeType.STRING },
      globalSecondaryIndexes: [{
        indexName: 'byOwner',
        partitionKey: { name: 'ownerSub', type: dynamodb.AttributeType.STRING },
        sortKey: { name: 'startAt', type: dynamodb.AttributeType.STRING },
      }],
    });
    const approvals = table('Approvals', 'approvalId', {
      timeToLiveAttribute: 'ttl',
      globalSecondaryIndexes: [{
        indexName: 'byApprover',
        partitionKey: { name: 'approverKey', type: dynamodb.AttributeType.STRING },
        sortKey: { name: 'createdAt', type: dynamodb.AttributeType.NUMBER },
      }],
    });
    const usage = table('Usage', 'usageKey', { timeToLiveAttribute: 'expireAt' });

    // ② 利用者：管理者だけがユーザーを作れるユーザープールと、総務のグループ
    const userPool = new cognito.UserPool(this, 'UserPool', {
      userPoolName: `${PREFIX}-users`,
      selfSignUpEnabled: false,
      signInAliases: { username: true },
      passwordPolicy: { minLength: 12, requireLowercase: true, requireUppercase: true, requireDigits: true, requireSymbols: false },
      accountRecovery: cognito.AccountRecovery.NONE,
      removalPolicy: RemovalPolicy.DESTROY,
    });
    new cognito.CfnUserPoolGroup(this, 'SoumuGroup', { userPoolId: userPool.userPoolId, groupName: 'soumu' });
    const client = userPool.addClient('CliClient', {
      userPoolClientName: `${PREFIX}-cli`,
      // 学習用：コマンドの画面からサインインするため。本番の画面では、マネージドログイン + PKCE にする
      authFlows: { userPassword: true },
      disableOAuth: true,
      accessTokenValidity: Duration.hours(1),
      preventUserExistenceErrors: true,
    });

    // ③ ガードレール：プロンプト攻撃などの文を見つける。日本語は Standard ティアだけが対応
    const guardrail = new bedrock.CfnGuardrail(this, 'Guardrail', {
      name: `${PREFIX}-guardrail`,
      description: 'Detects prompt attacks in user input and in tool results',
      blockedInputMessaging: 'この頼みごとは受け付けられません。',
      blockedOutputsMessaging: 'この内容は表示できません。',
      contentPolicyConfig: {
        contentFiltersTierConfig: { tierName: 'STANDARD' },
        filtersConfig: [
          { type: 'PROMPT_ATTACK', inputStrength: 'HIGH', outputStrength: 'NONE' },
          { type: 'HATE', inputStrength: 'MEDIUM', outputStrength: 'MEDIUM' },
          { type: 'VIOLENCE', inputStrength: 'MEDIUM', outputStrength: 'MEDIUM' },
        ],
      },
      // Standard ティアには、リージョンをまたぐ処理の指定が要る
      crossRegionConfig: { guardrailProfileArn: `arn:${this.partition}:bedrock:${this.region}:${this.account}:guardrail-profile/apac.guardrail.v1:0` },
    });
    const guardrailVersion = new bedrock.CfnGuardrailVersion(this, 'GuardrailV1', {
      guardrailIdentifier: guardrail.attrGuardrailId,
      description: 'v1',
    });

    // ④ エージェントのロール：業務のデータは「読むだけ」。変える権限を、どこにも書かない
    const agentRole = new iam.Role(this, 'AgentRole', {
      roleName: `${PREFIX}-agent`,
      description: 'Agent on AgentCore Runtime: read data, create approval requests, call one model',
      assumedBy: new iam.ServicePrincipal('bedrock-agentcore.amazonaws.com', {
        conditions: {
          StringEquals: { 'aws:SourceAccount': this.account },
          ArnLike: { 'aws:SourceArn': `arn:${this.partition}:bedrock-agentcore:${this.region}:${this.account}:*` },
        },
      }),
    });
    const allow = (sid: string, actions: string[], resources: string[], conditions?: Record<string, unknown>) =>
      agentRole.addToPrincipalPolicy(new iam.PolicyStatement({ sid, actions, resources, conditions }));
    allow('ReadBusinessData', ['dynamodb:GetItem', 'dynamodb:Query'], [data.tableArn, `${data.tableArn}/index/byOwner`]);
    allow('CreateApprovalRequest', ['dynamodb:PutItem'], [approvals.tableArn]);
    allow('CountTokens', ['dynamodb:GetItem', 'dynamodb:UpdateItem'], [usage.tableArn]);
    allow('CheckText', ['bedrock:ApplyGuardrail'], [
      guardrail.attrGuardrailArn,
      `arn:${this.partition}:bedrock:*:${this.account}:guardrail-profile/apac.guardrail.v1:0`,
    ]);
    for (const s of modelArns(this, props.modelId)) {
      allow(s.sid, ['bedrock:InvokeModel'], s.resources, s.conditions);
    }

    // ⑤ エージェント：AgentCore Runtime に、ZIP のまま置く
    const bundle = pythonBundle('agent', true);
    const runtime = new agentcore.Runtime(this, 'Runtime', {
      runtimeName: 'ai_agent_assistant', // ハイフンは使えない
      description: 'Meeting room and equipment assistant',
      executionRole: agentRole,
      // 会話の番号を利用者に結び付けるしくみは V2 だけにある。既定に任せず、はっきり書く
      platformVersion: agentcore.PlatformVersion.V2,
      agentRuntimeArtifact: agentcore.AgentRuntimeArtifact.fromCodeAsset({
        path: bundle.path,
        ...bundle.options,
        runtime: agentcore.AgentCoreRuntime.PYTHON_3_13,
        entrypoint: ['main.py'],
      }),
      // 入口で Cognito のトークンを検証し、そのままコードに渡す
      authorizerConfiguration: agentcore.RuntimeAuthorizerConfiguration.usingCognito(userPool, [client]),
      requestHeaderConfiguration: { allowlistedHeaders: ['Authorization'] },
      lifecycleConfiguration: { idleRuntimeSessionTimeout: Duration.minutes(5), maxLifetime: Duration.minutes(30) },
      environmentVariables: {
        APP_REGION: this.region,
        MODEL_ID: props.modelId,
        PROMPT_VERSION: props.promptVersion,
        DAILY_TOKENS: String(props.dailyTokens),
        DATA_TABLE: data.tableName,
        APPROVALS_TABLE: approvals.tableName,
        USAGE_TABLE: usage.tableName,
        GUARDRAIL_ID: guardrail.attrGuardrailId,
        GUARDRAIL_VERSION: guardrailVersion.attrVersion,
      },
    });
    // ロールの権限がそろってから、Runtime を作る
    runtime.node.addDependency(agentRole.node.findChild('DefaultPolicy'));

    // ⑥ 承認の Lambda：業務のデータを変えられるのは、このロールだけ
    const functionName = `${PREFIX}-approvals`;
    const approvalBundle = pythonBundle('lambda/approvals', false);
    const approvalFn = new lambda.Function(this, 'ApprovalsFunction', {
      functionName,
      runtime: lambda.Runtime.PYTHON_3_13,
      architecture: lambda.Architecture.ARM_64,
      handler: 'handler.handler',
      code: lambda.Code.fromAsset(approvalBundle.path, approvalBundle.options),
      memorySize: 512,
      timeout: Duration.seconds(15),
      environment: { DATA_TABLE: data.tableName, APPROVALS_TABLE: approvals.tableName },
      logGroup: new logs.LogGroup(this, 'ApprovalsLog', {
        logGroupName: `/aws/lambda/${functionName}`,
        retention: logs.RetentionDays.ONE_WEEK,
        removalPolicy: RemovalPolicy.DESTROY,
      }),
    });
    approvalFn.addToRolePolicy(new iam.PolicyStatement({
      sid: 'ChangeBusinessData',
      actions: ['dynamodb:GetItem', 'dynamodb:PutItem', 'dynamodb:UpdateItem', 'dynamodb:DeleteItem'],
      resources: [data.tableArn],
    }));
    approvalFn.addToRolePolicy(new iam.PolicyStatement({
      sid: 'CloseApprovalRequest',
      actions: ['dynamodb:GetItem', 'dynamodb:Query', 'dynamodb:UpdateItem'],
      resources: [approvals.tableArn, `${approvals.tableArn}/index/byApprover`],
    }));

    // ⑦ 承認の API：モデルを通らない、人だけの入口
    const api = new apigwv2.HttpApi(this, 'ApprovalsApi', {
      apiName: `${PREFIX}-approvals`,
      createDefaultStage: false,
      defaultAuthorizer: new HttpUserPoolAuthorizer('CognitoAuthorizer', userPool, { userPoolClients: [client] }),
    });
    api.addStage('MainStage', { stageName: '$default', autoDeploy: true, throttle: { rateLimit: 10, burstLimit: 20 } });
    const integration = new HttpLambdaIntegration('ApprovalsIntegration', approvalFn);
    for (const [method, path] of [
      [apigwv2.HttpMethod.GET, '/approvals'],
      [apigwv2.HttpMethod.GET, '/approvals/{id}'],
      [apigwv2.HttpMethod.POST, '/approvals/{id}/approve'],
      [apigwv2.HttpMethod.POST, '/approvals/{id}/reject'],
    ] as const) {
      api.addRoutes({ path, methods: [method], integration });
    }

    // ⑧ 出力：tools/ のプログラムが outputs.json から読む
    const outputs: Record<string, string> = {
      RuntimeArn: runtime.agentRuntimeArn,
      RuntimeId: runtime.agentRuntimeId,
      ApprovalsApiUrl: api.apiEndpoint,
      UserPoolId: userPool.userPoolId,
      UserPoolClientId: client.userPoolClientId,
      DataTableName: data.tableName,
      GuardrailId: guardrail.attrGuardrailId,
      GuardrailVersion: guardrailVersion.attrVersion,
      ModelId: props.modelId,
      AgentRoleName: agentRole.roleName,
    };
    for (const [key, value] of Object.entries(outputs)) new CfnOutput(this, key, { value });
  }
}
