# 03 インフラを構築しよう (CDK)

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 手順書とナレッジベース →](04-knowledge-base.md)

## この章のゴール

- CDK のコード（`infra/lib/manual-qa-stack.ts`）が、どの AWS リソースを作るのかを読み取れる
- `cdk deploy` でスタックを作成し、出力（Outputs）をメモできる
- コンソールで、ナレッジベース・ベクトルバケット・ガードレールができていることを確認できる

---

## 1. CDK のファイル構成

```text
infra/
├── bin/app.ts                ← アプリの入り口。cdk.json の設定を読んでスタックを作る
├── lib/manual-qa-stack.ts    ← この教材のリソースをすべて定義している（①〜⑨）
├── cdk.json                  ← 設定値（モデル ID・チャンクの大きさなど）
└── package.json
```

`infra/cdk.json` の `context` に、あとで変えたくなる値をまとめてあります。

```json
"context": {
  "region": "ap-northeast-1",
  "generationModelId": "jp.anthropic.claude-haiku-5-5",
  "generationAdditionalFields": { "thinking": { "type": "disabled" } },
  "embeddingModelId": "amazon.titan-embed-text-v2:0",
  "embeddingDimensions": 1024,
  "chunkMaxTokens": 300,
  "chunkOverlapPercentage": 20,
  "numberOfResults": 5,
  "guardrailProfileId": "apac.guardrail.v1:0",
  "appGuardrailVersion": "DRAFT"
}
```

> [!NOTE]
> この教材のナレッジベースやガードレールは、CDK の **L1 コンストラクト**（名前が `Cfn` で始まるクラス）で書いています。L1 は CloudFormation の設定項目をそのまま書く方式なので、AWS のドキュメントの項目名と 1 対 1 で対応し、何を設定しているかが分かりやすいのが利点です。

## 2. コードを読もう（①〜⑨）

`infra/lib/manual-qa-stack.ts` を開いてください。コメントの番号 ①〜⑨ と、この説明の番号は同じです。

### ① S3 バケット（手順書の置き場）

```ts
const docsBucket = new s3.Bucket(this, 'DocsBucket', {
  bucketName: `${project}-docs-${Aws.ACCOUNT_ID}`,
  blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
  removalPolicy: RemovalPolicy.DESTROY,
  autoDeleteObjects: true, // cdk destroy で中身ごと消す（学習用）
});
```

- 手順書（`*.md`）とメタデータ（`*.md.metadata.json`）を置くバケットです。名前にアカウント ID を付けて、世界で一意にしています。
- `autoDeleteObjects: true` で、`cdk destroy` のときに中身ごと消えるようにしています。

### ② S3 Vectors（ベクトルの保存先）

```ts
const vectorIndex = new s3vectors.CfnIndex(this, 'VectorIndex', {
  vectorBucketArn: vectorBucket.attrVectorBucketArn,
  indexName: 'manuals-index',
  dataType: 'float32',
  dimension: props.embeddingDimensions, // 埋め込みモデルの次元数と必ず一致させる
  distanceMetric: 'cosine',
  metadataConfiguration: {
    nonFilterableMetadataKeys: ['AMAZON_BEDROCK_TEXT', 'AMAZON_BEDROCK_METADATA'],
  },
});
```

- **ベクトルバケット** は、ベクトル専用の S3 バケットです。その中に **ベクトルインデックス**（ベクトルを入れる箱）を作ります。
- `dimension`（次元数）は、埋め込みモデル（Titan V2 は 1,024）と **必ず同じ** にします。違うと取り込みに失敗します。
- `distanceMetric: 'cosine'` は、「近さ」をベクトルの向きの近さ（コサイン類似度）で測るという意味です。
- `nonFilterableMetadataKeys` には、ナレッジベースが保存する **チャンクの本文**（`AMAZON_BEDROCK_TEXT`）などを指定します。これらは大きいので「検索の絞り込みには使わない」メタデータにしておく必要があります。

> [!IMPORTANT]
> コンソールのクイック作成では自動で設定されますが、CDK や CloudFormation で作るときは `nonFilterableMetadataKeys` を **自分で書かないと、取り込みでエラーになります**。

### ③ ナレッジベース用の IAM ロール

```ts
assumedBy: new iam.ServicePrincipal('bedrock.amazonaws.com', {
  conditions: {
    StringEquals: { 'aws:SourceAccount': Aws.ACCOUNT_ID },
    ArnLike: { 'aws:SourceArn': `arn:aws:bedrock:${Aws.REGION}:${Aws.ACCOUNT_ID}:knowledge-base/*` },
  },
}),
```

- ナレッジベースは、このロールを使って **S3 から手順書を読み**、**埋め込みモデルを呼び**、**S3 Vectors に書き込み** ます。
- `conditions` は「自分のアカウントのナレッジベースだけがこのロールを使える」という制限です（**混乱した代理問題** の対策）。
- 許可は、必要な操作（`s3:GetObject`、`bedrock:InvokeModel`、`s3vectors:PutVectors` など）と、必要なリソースだけに絞っています。

### ④ ナレッジベース

```ts
knowledgeBaseConfiguration: {
  type: 'VECTOR',
  vectorKnowledgeBaseConfiguration: {
    embeddingModelArn,
    embeddingModelConfiguration: {
      bedrockEmbeddingModelConfiguration: { dimensions: props.embeddingDimensions, embeddingDataType: 'FLOAT32' },
    },
  },
},
storageConfiguration: {
  type: 'S3_VECTORS',
  s3VectorsConfiguration: { indexArn: vectorIndex.attrIndexArn },
},
```

- 「**どの埋め込みモデル** で、**どのベクトルストア** に保存するか」を結びつけます。
- 埋め込みモデルは、あとから変えられません（変えるとナレッジベースの作り直しになります）。

### ⑤ データソース（取り込む場所とチャンク分割の方法）

```ts
dataSourceConfiguration: {
  type: 'S3',
  s3Configuration: { bucketArn: docsBucket.bucketArn, inclusionPrefixes: ['manuals/'] },
},
vectorIngestionConfiguration: {
  chunkingConfiguration: {
    chunkingStrategy: 'FIXED_SIZE',
    fixedSizeChunkingConfiguration: { maxTokens: props.chunkMaxTokens, overlapPercentage: props.chunkOverlapPercentage },
  },
},
```

- ①のバケットの **`manuals/` フォルダの中だけ** を取り込みます。
- チャンク分割は **固定サイズ（最大 300 トークン、20% 重ねる）** です。詳しくは 04 章で説明します。
- `dataDeletionPolicy: 'DELETE'` で、データソースを消したときにベクトルも消えるようにしています。

> [!NOTE]
> チャンク分割の設定は、データソースを作ったあとに変更できません。`cdk.json` の値を変えると、データソースが **作り直し** になります。名前に設定値を入れている（`manuals-fixed-300-20`）のは、作り直しのときに名前がぶつからないようにするためです。

### ⑥ ガードレール

```ts
crossRegionConfig: { guardrailProfileArn },
topicPolicyConfig: {
  topicsTierConfig: { tierName: 'STANDARD' },
  topicsConfig: [
    { name: 'Personal-compensation', type: 'DENY', definition: '特定の社員（自分以外の個人）の給与額・…', examples: [...] },
    { name: 'Legal-advice', type: 'DENY', definition: '個別の事情について、法律上の判断・…', examples: [...] },
  ],
},
```

- **禁止トピック**（個人の処遇・法律相談）、**コンテンツフィルタ**（有害な表現・プロンプト攻撃）、**個人情報**（メール・電話・社員番号のマスキング）、**グラウンディング**（根拠のない回答を止める）を設定しています。
- 日本語の禁止トピックやコンテンツフィルタを使うには、**Standard 階層**（`tierName: 'STANDARD'`）が必要です。Standard 階層は **クロスリージョン推論**（`crossRegionConfig`）が前提なので、ガードレールプロファイル `apac.guardrail.v1:0` を指定しています。
- `CfnGuardrailVersion` で、変更できないスナップショット（バージョン `1`）も作っています。詳しくは 07 章で使います。

> [!WARNING]
> `apac.guardrail.v1:0` を使うと、ガードレールの処理は **東京以外のアジア太平洋のリージョン**（大阪・ソウル・シンガポール・シドニー・ムンバイ）でも行われることがあります。回答を作るモデル（`jp.`）は国内だけですが、ガードレールは国外で処理される可能性がある点に注意してください（07 章で考えます）。

### ⑦ Lambda（質問に答える関数）

```ts
timeout: Duration.seconds(29), // HTTP API の待ち時間の上限（30 秒）に合わせる
environment: {
  KNOWLEDGE_BASE_ID: knowledgeBase.attrKnowledgeBaseId,
  MODEL_ID: props.generationModelId,
  MODEL_ARN: modelProfileArn,
  ADDITIONAL_MODEL_FIELDS: JSON.stringify(props.generationAdditionalFields),
  GUARDRAIL_ID: guardrail.attrGuardrailId,
  GUARDRAIL_VERSION: props.appGuardrailVersion,
  ...
},
logGroup: qaLogGroup,
```

- `lambda/qa/` のコード（Python）を動かします。中身は 05 章で読みます。
- ナレッジベースの ID やモデル ID などは **環境変数** で渡しています。
- ログの保存先（`/aws/lambda/manual-qa-assistant-qa`）は、**保存期間 1 週間** のロググループとして明示的に作り、`cdk destroy` で消えるようにしています。
- 権限は、`bedrock:Retrieve`（検索）、`bedrock:InvokeModel`（回答生成）、`bedrock:ApplyGuardrail`（ガードレール）などに絞っています。推論プロファイルを使うときは、**プロファイルの ARN と、ルーティング先のリージョンの元モデルの ARN の両方** に許可が必要です。

### ⑧ API Gateway（HTTP API）

```ts
const httpApi = new apigwv2.HttpApi(this, 'QaApi', {
  corsPreflight: { allowOrigins: ['*'], allowMethods: [apigwv2.CorsHttpMethod.POST], allowHeaders: ['content-type'] },
});
httpApi.addRoutes({ path: '/ask', methods: [apigwv2.HttpMethod.POST], integration: new HttpLambdaIntegration('AskIntegration', qaFunction) });
```

- `POST /ask` に JSON で質問を送ると、⑦の Lambda が呼ばれます。
- CORS を設定して、手元の PC で開いたチャット画面（06 章）からも呼べるようにしています。

> [!WARNING]
> **学習用のため、この API には認証がありません。** URL を知っている人は誰でも質問でき、そのたびに生成 AI の費用がかかります。URL を他の人に教えたり、SNS などに貼ったりしないでください。本番では **Amazon Cognito** などでログインした人だけが使えるようにします（09 章）。

### ⑨ 出力（Outputs）

デプロイが終わると、次の章で使う値（バケット名、ナレッジベース ID、API の URL など）が表示されます。

## 3. デプロイする

`infra` フォルダで、次を実行します。

```bash
npx cdk deploy
```

IAM の変更を確認するメッセージが出たら、`y` を入力します。**3〜5 分ほど** で終わります。

> [!TIP]
> デプロイの前に `npx cdk synth` を実行すると、作られる CloudFormation テンプレートを確認できます（AWS には何も作られません）。

## 4. 出力（Outputs）をメモする

成功すると、次のように表示されます（値は人によって違います）。

```text
Outputs:
ManualQaStack.ApiUrl = https://xxxxxxxxxx.execute-api.ap-northeast-1.amazonaws.com/ask
ManualQaStack.DataSourceId = XXXXXXXXXX
ManualQaStack.DocsBucketName = manual-qa-assistant-docs-xxxxxxxxxxxx
ManualQaStack.GuardrailId = xxxxxxxxxxxx
ManualQaStack.GuardrailVersion = 1
ManualQaStack.KnowledgeBaseId = XXXXXXXXXX
ManualQaStack.ModelId = jp.anthropic.claude-haiku-5-5
ManualQaStack.VectorBucketName = manual-qa-assistant-vectors-xxxxxxxxxxxx
```

**`ApiUrl` は 06 章で使う** ので、メモしておきましょう。`tools/` のスクリプトは、これらの値をスタックから自動で読み込みます。

> [!NOTE]
> Outputs を見失った場合は、次のコマンドで再表示できます。
> ```bash
> aws cloudformation describe-stacks --stack-name ManualQaStack --query "Stacks[0].Outputs" --output table
> ```

## 5. コンソールで確認してみよう

リージョンが **東京** になっていることを確認してから、次のリソースを確認しましょう。

| コンソール | 確認するもの |
|---|---|
| CloudFormation | スタック `ManualQaStack` が `CREATE_COMPLETE` |
| Amazon Bedrock → ナレッジベース | `manual-qa-assistant-kb`（ステータス：利用可能）。データソース `manuals-fixed-300-20` |
| Amazon S3 → ベクトルバケット | `manual-qa-assistant-vectors-…` の中にインデックス `manuals-index`（次元 1024・コサイン） |
| Amazon S3 → 汎用バケット | `manual-qa-assistant-docs-…`（まだ空） |
| Amazon Bedrock → ガードレール | `manual-qa-assistant-guardrail`（作業中の下書き `DRAFT` とバージョン `1`） |
| Lambda → 関数 | `manual-qa-assistant-qa` |

この時点では、ナレッジベースは **空っぽ** です。次の章で手順書を入れます。

---

## ✅ チェックリスト

- [ ] `npx cdk deploy` が成功し、Outputs が表示された
- [ ] `ApiUrl` をメモした
- [ ] コンソールで、ナレッジベース・ベクトルインデックス・ガードレールを確認した

## 💡 考えてみよう

- ベクトルインデックスの `dimension`（1,024）と埋め込みモデルの次元数が違っていたら、何が起きるでしょうか？
- Lambda のロールに `bedrock:*`（Bedrock のすべての操作）を許可すると楽ですが、どんな問題があるでしょうか？

<details>
<summary>解答例</summary>

- 埋め込みモデルが作るベクトルの長さと、インデックスが受け付けるベクトルの長さが合わないので、取り込み（ベクトルの書き込み）が失敗します。次元数はインデックスを作ったあとに変更できないため、作り直しが必要です。
- Lambda のコードに不具合や攻撃があったときに、ナレッジベースやガードレールを削除したり、高価なモデルを呼び出したりできてしまいます。必要な操作とリソースだけを許可する **最小権限** にしておけば、被害を小さくできます。

</details>

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 手順書とナレッジベース →](04-knowledge-base.md)
