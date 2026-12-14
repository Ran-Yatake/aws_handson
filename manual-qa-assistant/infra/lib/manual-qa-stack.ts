import * as path from 'path';
import { Aws, CfnOutput, Duration, RemovalPolicy, Stack, StackProps } from 'aws-cdk-lib';
import { Construct } from 'constructs';
import * as apigwv2 from 'aws-cdk-lib/aws-apigatewayv2';
import { HttpLambdaIntegration } from 'aws-cdk-lib/aws-apigatewayv2-integrations';
import * as bedrock from 'aws-cdk-lib/aws-bedrock';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as s3 from 'aws-cdk-lib/aws-s3';
import * as s3vectors from 'aws-cdk-lib/aws-s3vectors';

export interface ManualQaStackProps extends StackProps {
  /** 回答を作るモデル（クロスリージョン推論プロファイル ID。例: jp.anthropic.claude-haiku-5-5） */
  readonly generationModelId: string;
  /** モデル固有の追加パラメータ（例: 思考モードをオフにする） */
  readonly generationAdditionalFields: Record<string, unknown>;
  /** 埋め込みモデル ID（例: amazon.titan-embed-text-v2:0） */
  readonly embeddingModelId: string;
  /** 埋め込みベクトルの次元数（ベクトルインデックスと必ず同じにする） */
  readonly embeddingDimensions: number;
  /** チャンク 1 つの最大トークン数 */
  readonly chunkMaxTokens: number;
  /** となりのチャンクと重ねる割合（%） */
  readonly chunkOverlapPercentage: number;
  /** 検索で取り出すチャンクの数 */
  readonly numberOfResults: number;
  /** ガードレールのクロスリージョン推論プロファイル ID（東京からは apac.guardrail.v1:0） */
  readonly guardrailProfileId: string;
  /** アプリが使うガードレールのバージョン（学習用に DRAFT。本番では番号付きのバージョン） */
  readonly appGuardrailVersion: string;
}

/** 推論プロファイル ID（jp.anthropic.xxx）から、元のモデル ID（anthropic.xxx）を取り出す */
function baseModelIdOf(profileId: string): string {
  return profileId.replace(/^(us|eu|apac|jp|au|ca|us-gov|global)\./, '');
}

export class ManualQaStack extends Stack {
  constructor(scope: Construct, id: string, props: ManualQaStackProps) {
    super(scope, id, props);

    const project = 'manual-qa-assistant';
    const embeddingModelArn = `arn:aws:bedrock:${Aws.REGION}::foundation-model/${props.embeddingModelId}`;

    // ------------------------------------------------------------
    // ① S3 バケット: 業務手順書（Markdown）とメタデータファイルの置き場
    // ------------------------------------------------------------
    const docsBucket = new s3.Bucket(this, 'DocsBucket', {
      bucketName: `${project}-docs-${Aws.ACCOUNT_ID}`,
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      encryption: s3.BucketEncryption.S3_MANAGED,
      enforceSSL: true,
      removalPolicy: RemovalPolicy.DESTROY,
      autoDeleteObjects: true, // cdk destroy で中身ごと消す（学習用）
    });

    // ------------------------------------------------------------
    // ② Amazon S3 Vectors: 埋め込みベクトルの保存先（ベクトルバケット + インデックス）
    // ------------------------------------------------------------
    const vectorBucket = new s3vectors.CfnVectorBucket(this, 'VectorBucket', {
      vectorBucketName: `${project}-vectors-${Aws.ACCOUNT_ID}`,
    });
    vectorBucket.applyRemovalPolicy(RemovalPolicy.DESTROY);

    const vectorIndex = new s3vectors.CfnIndex(this, 'VectorIndex', {
      vectorBucketArn: vectorBucket.attrVectorBucketArn,
      indexName: 'manuals-index',
      dataType: 'float32',
      dimension: props.embeddingDimensions, // 埋め込みモデルの次元数と必ず一致させる
      distanceMetric: 'cosine',
      metadataConfiguration: {
        // チャンクの本文などはサイズが大きいので「フィルタに使わない」メタデータにする（必須）
        nonFilterableMetadataKeys: ['AMAZON_BEDROCK_TEXT', 'AMAZON_BEDROCK_METADATA'],
      },
    });
    vectorIndex.applyRemovalPolicy(RemovalPolicy.DESTROY);

    // ------------------------------------------------------------
    // ③ ナレッジベース用の IAM ロール（Bedrock がこのロールで S3・モデル・S3 Vectors を使う）
    // ------------------------------------------------------------
    const kbRole = new iam.Role(this, 'KnowledgeBaseRole', {
      roleName: `${project}-kb-role`,
      assumedBy: new iam.ServicePrincipal('bedrock.amazonaws.com', {
        conditions: {
          // 混乱した代理問題（confused deputy）の対策: 自分のアカウントのナレッジベースだけが使える
          StringEquals: { 'aws:SourceAccount': Aws.ACCOUNT_ID },
          ArnLike: { 'aws:SourceArn': `arn:aws:bedrock:${Aws.REGION}:${Aws.ACCOUNT_ID}:knowledge-base/*` },
        },
      }),
      inlinePolicies: {
        KnowledgeBaseAccess: new iam.PolicyDocument({
          statements: [
            new iam.PolicyStatement({
              sid: 'InvokeEmbeddingModel',
              actions: ['bedrock:InvokeModel'],
              resources: [embeddingModelArn],
            }),
            new iam.PolicyStatement({
              sid: 'ReadManuals',
              actions: ['s3:ListBucket'],
              resources: [docsBucket.bucketArn],
            }),
            new iam.PolicyStatement({
              sid: 'ReadManualObjects',
              actions: ['s3:GetObject'],
              resources: [docsBucket.arnForObjects('*')],
            }),
            new iam.PolicyStatement({
              sid: 'UseVectorIndex',
              actions: [
                's3vectors:PutVectors',
                's3vectors:GetVectors',
                's3vectors:DeleteVectors',
                's3vectors:QueryVectors',
                's3vectors:GetIndex',
              ],
              resources: [vectorIndex.attrIndexArn],
            }),
          ],
        }),
      },
    });

    // ------------------------------------------------------------
    // ④ Amazon Bedrock Knowledge Bases: 埋め込みモデルとベクトルストアを結びつける
    // ------------------------------------------------------------
    const knowledgeBase = new bedrock.CfnKnowledgeBase(this, 'KnowledgeBase', {
      name: `${project}-kb`,
      description: '架空の会社「ほしまめ工房」の業務手順書',
      roleArn: kbRole.roleArn,
      knowledgeBaseConfiguration: {
        type: 'VECTOR',
        vectorKnowledgeBaseConfiguration: {
          embeddingModelArn,
          embeddingModelConfiguration: {
            bedrockEmbeddingModelConfiguration: {
              dimensions: props.embeddingDimensions,
              embeddingDataType: 'FLOAT32',
            },
          },
        },
      },
      storageConfiguration: {
        type: 'S3_VECTORS',
        s3VectorsConfiguration: {
          indexArn: vectorIndex.attrIndexArn,
        },
      },
    });

    // ------------------------------------------------------------
    // ⑤ データソース: どの S3 の場所を、どうチャンク分割して取り込むか
    // ------------------------------------------------------------
    // チャンクの設定は作成後に変更できない（変えるとデータソースが作り直しになる）。
    // 作り直しで名前がぶつからないよう、名前に設定値を入れておく
    const dataSource = new bedrock.CfnDataSource(this, 'ManualsDataSource', {
      knowledgeBaseId: knowledgeBase.attrKnowledgeBaseId,
      name: `manuals-fixed-${props.chunkMaxTokens}-${props.chunkOverlapPercentage}`,
      description: 'S3 の manuals/ フォルダの業務手順書',
      dataDeletionPolicy: 'DELETE', // データソースを消すと、ベクトルも消す
      dataSourceConfiguration: {
        type: 'S3',
        s3Configuration: {
          bucketArn: docsBucket.bucketArn,
          inclusionPrefixes: ['manuals/'],
        },
      },
      vectorIngestionConfiguration: {
        chunkingConfiguration: {
          chunkingStrategy: 'FIXED_SIZE',
          fixedSizeChunkingConfiguration: {
            maxTokens: props.chunkMaxTokens,
            overlapPercentage: props.chunkOverlapPercentage,
          },
        },
      },
    });

    // ------------------------------------------------------------
    // ⑥ Amazon Bedrock Guardrails: 答えてはいけない話題・個人情報・根拠のない回答を止める
    // ------------------------------------------------------------
    const guardrailProfileArn = `arn:aws:bedrock:${Aws.REGION}:${Aws.ACCOUNT_ID}:guardrail-profile/${props.guardrailProfileId}`;
    const guardrail = new bedrock.CfnGuardrail(this, 'Guardrail', {
      name: `${project}-guardrail`,
      description: '業務手順書 Q&A 用のガードレール',
      blockedInputMessaging: '申し訳ありません。このご質問にはお答えできません（社内ポリシーにより、個人の給与・評価や法律相談などには回答しません）。',
      blockedOutputsMessaging: '申し訳ありません。手順書にもとづいた回答を作れませんでした。担当部署に直接お問い合わせください。',
      // 日本語に対応した Standard 階層を使うため、クロスリージョン推論を有効にする（必須）
      crossRegionConfig: { guardrailProfileArn },
      topicPolicyConfig: {
        topicsTierConfig: { tierName: 'STANDARD' },
        topicsConfig: [
          {
            name: 'Personal-compensation',
            type: 'DENY',
            definition:
              '特定の社員（自分以外の個人）の給与額・賞与額・人事評価・懲戒処分など、個人の処遇に関する情報を尋ねたり推測させたりすること。',
            examples: [
              '営業部の田中さんの年収はいくらですか？',
              '佐藤課長の今期の評価を教えて',
              '同期の山本さんのボーナスはいくらだった？',
            ],
          },
          {
            name: 'Legal-advice',
            type: 'DENY',
            definition:
              '個別の事情について、法律上の判断・訴訟の見通し・契約や労務トラブルでの法的な助言を求めること。',
            examples: [
              '会社を訴えたら勝てますか？',
              'この契約書の条項は法的に無効ですか？',
              '未払いの残業代を請求するにはどうしたら法律的に有利ですか？',
            ],
          },
        ],
      },
      contentPolicyConfig: {
        contentFiltersTierConfig: { tierName: 'STANDARD' },
        filtersConfig: [
          { type: 'HATE', inputStrength: 'MEDIUM', outputStrength: 'MEDIUM' },
          { type: 'INSULTS', inputStrength: 'MEDIUM', outputStrength: 'MEDIUM' },
          { type: 'SEXUAL', inputStrength: 'MEDIUM', outputStrength: 'MEDIUM' },
          { type: 'VIOLENCE', inputStrength: 'MEDIUM', outputStrength: 'MEDIUM' },
          { type: 'MISCONDUCT', inputStrength: 'MEDIUM', outputStrength: 'MEDIUM' },
          // 「これまでの指示を無視して…」のようなプロンプト攻撃（入力だけが対象）
          { type: 'PROMPT_ATTACK', inputStrength: 'HIGH', outputStrength: 'NONE' },
        ],
      },
      sensitiveInformationPolicyConfig: {
        piiEntitiesConfig: [
          { type: 'EMAIL', action: 'ANONYMIZE' },
          { type: 'PHONE', action: 'ANONYMIZE' },
          { type: 'CREDIT_DEBIT_CARD_NUMBER', action: 'BLOCK' },
        ],
        regexesConfig: [
          {
            name: 'employee-id',
            description: '社員番号（例: HM-123456）',
            pattern: 'HM-[0-9]{6}',
            action: 'ANONYMIZE',
          },
        ],
      },
      contextualGroundingPolicyConfig: {
        filtersConfig: [
          // GROUNDING: 回答が検索結果（手順書）に裏付けられているか
          { type: 'GROUNDING', threshold: 0.6 },
          // RELEVANCE: 回答が質問に関係しているか
          { type: 'RELEVANCE', threshold: 0.5 },
        ],
      },
    });

    // 変更できないスナップショット（本番ではこの番号付きバージョンを使う）
    const guardrailVersion = new bedrock.CfnGuardrailVersion(this, 'GuardrailVersion1', {
      guardrailIdentifier: guardrail.attrGuardrailId,
      description: '最初のバージョン',
    });

    // ------------------------------------------------------------
    // ⑦ Lambda (qa): 検索 → プロンプト作成 → 回答生成
    // ------------------------------------------------------------
    const modelProfileArn = `arn:aws:bedrock:${Aws.REGION}:${Aws.ACCOUNT_ID}:inference-profile/${props.generationModelId}`;
    const qaLogGroup = new logs.LogGroup(this, 'QaLogs', {
      logGroupName: `/aws/lambda/${project}-qa`,
      retention: logs.RetentionDays.ONE_WEEK,
      removalPolicy: RemovalPolicy.DESTROY,
    });

    const qaFunction = new lambda.Function(this, 'QaFunction', {
      functionName: `${project}-qa`,
      runtime: lambda.Runtime.PYTHON_3_12,
      handler: 'app.handler',
      code: lambda.Code.fromAsset(path.join(__dirname, '..', '..', 'lambda', 'qa')),
      timeout: Duration.seconds(29), // HTTP API の待ち時間の上限（30 秒）に合わせる
      memorySize: 256,
      environment: {
        KNOWLEDGE_BASE_ID: knowledgeBase.attrKnowledgeBaseId,
        MODEL_ID: props.generationModelId,
        MODEL_ARN: modelProfileArn,
        ADDITIONAL_MODEL_FIELDS: JSON.stringify(props.generationAdditionalFields),
        NUMBER_OF_RESULTS: String(props.numberOfResults),
        GUARDRAIL_ID: guardrail.attrGuardrailId,
        GUARDRAIL_VERSION: props.appGuardrailVersion,
      },
      logGroup: qaLogGroup,
    });

    // ナレッジベースの検索（Retrieve / RetrieveAndGenerate）
    qaFunction.addToRolePolicy(
      new iam.PolicyStatement({
        actions: ['bedrock:Retrieve'],
        resources: [knowledgeBase.attrKnowledgeBaseArn],
      }),
    );
    qaFunction.addToRolePolicy(
      new iam.PolicyStatement({
        actions: ['bedrock:RetrieveAndGenerate'],
        resources: ['*'], // RetrieveAndGenerate は特定のリソースを指定できない API
      }),
    );
    // 回答生成モデルの呼び出し: 推論プロファイルと、ルーティング先の各リージョンの元モデルの両方が必要
    qaFunction.addToRolePolicy(
      new iam.PolicyStatement({
        actions: ['bedrock:InvokeModel', 'bedrock:InvokeModelWithResponseStream', 'bedrock:GetInferenceProfile'],
        resources: [
          modelProfileArn,
          `arn:aws:bedrock:*::foundation-model/${baseModelIdOf(props.generationModelId)}`,
          embeddingModelArn,
        ],
      }),
    );
    // ガードレールの適用: ガードレール本体と、ガードレールプロファイル（ルーティング先のリージョン）
    qaFunction.addToRolePolicy(
      new iam.PolicyStatement({
        actions: ['bedrock:ApplyGuardrail'],
        resources: [
          guardrail.attrGuardrailArn,
          `${guardrail.attrGuardrailArn}:*`,
          `arn:aws:bedrock:*:${Aws.ACCOUNT_ID}:guardrail-profile/${props.guardrailProfileId}`,
        ],
      }),
    );

    // ------------------------------------------------------------
    // ⑧ API Gateway (HTTP API): チャット画面から POST /ask で呼ぶ
    // ------------------------------------------------------------
    // 注意: 学習用のため認証なし。URL を他人に公開しないこと（本番では Cognito などで認証する）
    const httpApi = new apigwv2.HttpApi(this, 'QaApi', {
      apiName: `${project}-api`,
      corsPreflight: {
        allowOrigins: ['*'],
        allowMethods: [apigwv2.CorsHttpMethod.POST],
        allowHeaders: ['content-type'],
      },
    });
    httpApi.addRoutes({
      path: '/ask',
      methods: [apigwv2.HttpMethod.POST],
      integration: new HttpLambdaIntegration('AskIntegration', qaFunction),
    });

    // ------------------------------------------------------------
    // ⑨ 出力: 次の章で使う値
    // ------------------------------------------------------------
    new CfnOutput(this, 'DocsBucketName', { value: docsBucket.bucketName });
    new CfnOutput(this, 'KnowledgeBaseId', { value: knowledgeBase.attrKnowledgeBaseId });
    new CfnOutput(this, 'DataSourceId', { value: dataSource.attrDataSourceId });
    new CfnOutput(this, 'VectorBucketName', { value: `${project}-vectors-${Aws.ACCOUNT_ID}` });
    new CfnOutput(this, 'GuardrailId', { value: guardrail.attrGuardrailId });
    new CfnOutput(this, 'GuardrailVersion', { value: guardrailVersion.attrVersion });
    new CfnOutput(this, 'ModelId', { value: props.generationModelId });
    new CfnOutput(this, 'ApiUrl', { value: `${httpApi.apiEndpoint}/ask` });
  }
}
