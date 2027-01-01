# 07 環境分け：開発用と本番用

[← 06 部品とテスト](06-constructs-tests.md) ｜ [目次](../README.md) ｜ [次へ：08 運用 →](08-operations.md)

## この章のゴール

- 同じ設計図から、設定だけを変えて **開発用** と **本番用** の環境を作った
- **props**・**context**・**Stage** の役割の違いを言える
- データを持つスタックと、作り直せるスタックを **分けた**
- **スタックをまたぐ参照** が、テンプレートでどう書かれるか、外すときに何に気をつけるかがわかった

この章の終わりの形が、完成形の `infra/` です。

---

> [!NOTE]
> 料金：環境は 2 つになりますが、どれも使った分だけの課金です。実習の回数なら **ほぼ 0 円** です。本番用だけに付ける自動バックアップ（ポイントインタイムリカバリ）は、データの量で課金されますが、本 6 冊分なら 0 円とほとんど変わりません。

> [!IMPORTANT]
> 本番用（`MikazukiProd`）には、**うっかり消せない守り** を付けます。そのため、後片付けに手作業が増えます。やめるときは、必ず [10 章](10-cleanup.md) の手順で消してください。

コマンドは `work/` フォルダで実行します。

## 1. どう分けるか

![同じ設計図から、環境を 2 つ作る](../images/stages.svg)

環境ごとの違いを、コードのあちこちに `if` で書くと、すぐに読めなくなります。違いは **1 つのファイルに集めて**、部品には props で渡します。

| 道具 | 役割 | この教材での使い方 |
|---|---|---|
| **props** | 部品に設定を渡す | `config` を、Stage → Stack → Construct と渡していく |
| **Stage**（ステージ） | いくつかの Stack を、**環境 1 つ分** にまとめる入れ物 | `MikazukiDev`・`MikazukiProd` |
| **context**（コンテキスト） | `cdk.json` や `-c 名前=値` で、**外から** 値を渡す | 環境分けには使わない（CDK の動き方の設定だけ） |

> [!NOTE]
> ほかの教材では、`cdk.json` の `context` に設定を書いているものが多くあります。設定が数個だけなら、手軽でよい方法です。この教材で TypeScript のファイルに書くのは、**型の検査が効く**（書き間違いや、足し忘れに気づける）からです。
>
> `npx cdk deploy -c stage=prod` のように、コマンドで環境を切り替える方法もあります。ただし、打ち間違えると別の環境が変わります。Stage なら、**全部の環境が、いつもコードに書いてあり**、テストもまとめてできます。

> [!TIP]
> 学習では、2 つの環境を同じ AWS アカウントに作ります。実際の仕事では、**開発用と本番用の AWS アカウントを分ける** のがおすすめです。`env` に別のアカウントを書けば、同じコードのまま分けられます。

## 2. いまのスタックを消す

ここまでの `MikazukiBooks` は、1 つのスタックに全部が入っていました。新しい形ではスタックの名前が変わるので、先に消します。

```bash
npx cdk destroy
```

`y` と答えると、表もバケットも消えます（`DESTROY` と `autoDeleteObjects` のおかげで、中身ごと消えます）。

> [!NOTE]
> 本のデータは、`tools/books.py` でいつでも入れ直せるので、消してかまいません。本番で動いているスタックを 2 つに分けるときは、データを残すために、`cdk refactor`（プレビュー）や `cdk import` などを使った、慎重な作業になります。**最初から、データのスタックを分けておく** のが、いちばん楽です。

次の 3 つのファイルは、もう使いません。`work/` から消してください。

- `lib/books-stack.ts`
- `test/books-stack.test.ts`
- `test/snapshot.test.ts`

`lib/book-api.ts` は、そのまま使います。06 章で部品にしておいたおかげです。

## 3. 設定を 1 つのファイルに集める

`work/lib/env-config.ts` を作ります。

```typescript
import * as logs from 'aws-cdk-lib/aws-logs';

// ① 環境ごとに変えるものを、1 つの型にまとめる
export interface EnvConfig {
  /** 画面に出す環境の名前（半角の英数字） */
  readonly stageLabel: string;
  /** true にすると、表とバケットを消えないように守る */
  readonly protectData: boolean;
  readonly memorySize: number;
  readonly logRetention: logs.RetentionDays;
  /** 1 秒あたりに受け付けるリクエストの数 */
  readonly rateLimit: number;
}

// ② 開発用：すぐ作れて、すぐ消せる
export const devConfig: EnvConfig = {
  stageLabel: 'dev',
  protectData: false,
  memorySize: 256,
  logRetention: logs.RetentionDays.ONE_WEEK,
  rateLimit: 10,
};

// ③ 本番用：データを守る。ログは長く残す
export const prodConfig: EnvConfig = {
  stageLabel: 'prod',
  protectData: true,
  memorySize: 512,
  logRetention: logs.RetentionDays.ONE_MONTH,
  rateLimit: 50,
};
```

① の `interface` に項目を足すと、② と ③ の両方に書くまで、型のエラーになります。「**本番用だけ、設定を書き忘れた**」を防げます。

## 4. スタックを 2 つに分ける

### データのスタック

`work/lib/data-stack.ts` を作ります。

```typescript
import * as path from 'path';
import * as cdk from 'aws-cdk-lib';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as s3 from 'aws-cdk-lib/aws-s3';
import * as s3deploy from 'aws-cdk-lib/aws-s3-deployment';
import { Construct } from 'constructs';
import { EnvConfig } from './env-config';

const COVERS_DIR = path.join(__dirname, '../assets/covers');

export interface DataStackProps extends cdk.StackProps {
  readonly config: EnvConfig;
}

/** 状態（データ）を持つものだけを集めたスタック */
export class DataStack extends cdk.Stack {
  // ① ほかのスタックに渡すもの
  public readonly table: dynamodb.TableV2;
  public readonly covers: s3.Bucket;

  constructor(scope: Construct, id: string, props: DataStackProps) {
    super(scope, id, props);

    // ② 守る環境では残し（RETAIN）、守らない環境では一緒に消す（DESTROY）
    const { protectData } = props.config;
    const removalPolicy = protectData ? cdk.RemovalPolicy.RETAIN : cdk.RemovalPolicy.DESTROY;

    this.covers = new s3.Bucket(this, 'Covers', {
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      enforceSSL: true,
      removalPolicy,
      autoDeleteObjects: !protectData,
    });

    this.table = new dynamodb.TableV2(this, 'Books', {
      partitionKey: { name: 'bookId', type: dynamodb.AttributeType.STRING },
      billing: dynamodb.Billing.onDemand(),
      removalPolicy,
      // ③ 守る環境だけ：35 日前までの好きな時点に戻せるようにし、うっかり削除も止める
      pointInTimeRecoverySpecification: { pointInTimeRecoveryEnabled: protectData },
      deletionProtection: protectData,
    });

    new s3deploy.BucketDeployment(this, 'UploadCovers', {
      sources: [s3deploy.Source.asset(COVERS_DIR)],
      destinationBucket: this.covers,
      logGroup: new logs.LogGroup(this, 'UploadCoversLogs', {
        retention: props.config.logRetention,
        removalPolicy: cdk.RemovalPolicy.DESTROY,
      }),
    });

    new cdk.CfnOutput(this, 'CoversBucketName', { value: this.covers.bucketName });
    new cdk.CfnOutput(this, 'BooksTableName', { value: this.table.tableName });
  }
}
```

| 番号 | 解説 |
|---|---|
| ① | `public readonly` にして、API のスタックから使えるようにします |
| ② | `protectData` が `true` なら `RETAIN`、`false` なら `DESTROY`。`autoDeleteObjects` は `!protectData`（`!` は「〜ではない」）なので、本番用では付きません |
| ③ | **ポイントインタイムリカバリ**（PITR）は、35 日前までの好きな時点の状態に、新しい表として戻せる機能です。**削除保護** は、表を消す操作を断る設定です |

### API のスタック

`work/lib/api-stack.ts` を作ります。

```typescript
import * as cdk from 'aws-cdk-lib';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
import * as s3 from 'aws-cdk-lib/aws-s3';
import { Construct } from 'constructs';
import { BookApi } from './book-api';
import { EnvConfig } from './env-config';

export interface ApiStackProps extends cdk.StackProps {
  readonly config: EnvConfig;
  readonly table: dynamodb.TableV2;
  readonly covers: s3.Bucket;
}

/** 状態を持たないもの（いつでも作り直せるもの）のスタック */
export class ApiStack extends cdk.Stack {
  constructor(scope: Construct, id: string, props: ApiStackProps) {
    super(scope, id, props);

    // ① 06 章で作った部品を、設定だけ変えて使い回す
    const bookApi = new BookApi(this, 'BookApi', {
      table: props.table,
      covers: props.covers,
      stageLabel: props.config.stageLabel,
      memorySize: props.config.memorySize,
      logRetention: props.config.logRetention,
      rateLimit: props.config.rateLimit,
    });

    new cdk.CfnOutput(this, 'ApiUrl', { value: bookApi.url });
    new cdk.CfnOutput(this, 'FunctionName', { value: bookApi.handler.functionName });
  }
}
```

ほとんど、`BookApi` に設定を渡しているだけです。

### 2 つに分ける理由

| | データのスタック | API のスタック |
|---|---|---|
| 変わる回数 | 少ない | 多い |
| 失敗したときの怖さ | 大きい | 小さい（作り直せる） |
| 守り | 終了保護・RETAIN・削除保護 | とくになし |

よく変わるほうを何度デプロイしても、データのスタックには触れません。

> [!TIP]
> だからといって、サービスごとに細かく分けすぎると、次の「スタックをまたぐ参照」が増えて、かえって大変になります。まずは「**データを持つもの**」と「**それ以外**」の 2 つから始めるのがおすすめです。

## 5. Stage でまとめる

`work/lib/books-stage.ts` を作ります。

```typescript
import * as cdk from 'aws-cdk-lib';
import { Construct } from 'constructs';
import { ApiStack } from './api-stack';
import { DataStack } from './data-stack';
import { EnvConfig } from './env-config';

export interface BooksStageProps extends cdk.StageProps {
  readonly config: EnvConfig;
}

/** 1 つの環境（開発用、本番用など）に必要なスタックの、ひとそろい */
export class BooksStage extends cdk.Stage {
  constructor(scope: Construct, id: string, props: BooksStageProps) {
    super(scope, id, props);

    // ① 先にデータのスタック。守る環境では、スタックごと消せないようにする
    const data = new DataStack(this, 'Data', {
      config: props.config,
      terminationProtection: props.config.protectData,
      description: 'CDK basics: data (table and bucket)',
    });

    // ② 次に API のスタック。データのスタックの表とバケットを、そのまま渡す
    new ApiStack(this, 'Api', {
      config: props.config,
      table: data.table,
      covers: data.covers,
      description: 'CDK basics: API',
    });

    // ③ タグは Stage の境目を越えないので、App ではなく、ここで付ける
    cdk.Tags.of(this).add('Project', 'cdk-basics');
    cdk.Tags.of(this).add('Environment', props.config.stageLabel);
  }
}
```

| 番号 | 解説 |
|---|---|
| ① | `terminationProtection: true` は、CloudFormation の **終了保護** です。スタックを消す操作そのものを断ります |
| ② | `data.table` を渡すだけで、**別のスタックの表** を使えます。CDK が「データが先、API が後」の順番も決めてくれます |
| ③ | タグは **ここで** 付けます |

> [!CAUTION]
> ③ には、落とし穴があります。03 章のように `cdk.Tags.of(app)` と書いても、**Stage の中には届きません**。タグなどをまとめて付ける仕組み（Aspects）は、Stage の境目を越えないからです。エラーにはならず、タグが付かないだけなので、気づきにくいです。`infra/test/` には、これを見張るテストを入れてあります。

`work/bin/app.ts` を、次のように書き換えます。

```typescript
#!/usr/bin/env node
import 'source-map-support/register';
import * as cdk from 'aws-cdk-lib';
import { BooksStage } from '../lib/books-stage';
import { devConfig, prodConfig } from '../lib/env-config';

const app = new cdk.App();

// ① デプロイ先。学習では同じアカウントにするが、本番の現場ではアカウントを分ける
const env = { account: process.env.CDK_DEFAULT_ACCOUNT, region: 'ap-northeast-1' };

// ② 同じ設計図から、設定だけを変えて 2 つの環境を作る
new BooksStage(app, 'MikazukiDev', { env, config: devConfig });
new BooksStage(app, 'MikazukiProd', { env, config: prodConfig });
```

ファイルがそろったら、確かめます。

```bash
npx cdk list
```

```text
MikazukiDev/Data (MikazukiDev-Data)
MikazukiDev/Api (MikazukiDev-Api)
MikazukiProd/Data (MikazukiProd-Data)
MikazukiProd/Api (MikazukiProd-Api)
```

左が、CDK のコマンドで指定する名前（パス）、括弧の中が、CloudFormation のスタックの名前です。

## 6. テストを新しくする

完成形のテストを写します。

**Windows (PowerShell)**

```powershell
Copy-Item ../infra/test/*.test.ts test/
```

**Mac / Linux**

```bash
cp ../infra/test/*.test.ts test/
```

```bash
npx jest -u
```

（スタックの形を変えたので、今回だけは `-u` で、スナップショットを新しくします。）`test/books-stage.test.ts` を開いて、大事なところを読みましょう。

```typescript
// ② どの環境でも守る決まり
describe.each([
  ['開発用', dev],
  ['本番用', prod],
])('%s：共通の決まり', (_name, built) => {
```

`describe.each` は、「この表の 1 行ごとに、同じテストをくり返す」という書き方です。**開発用にも本番用にも、同じ決まりが守られている** ことを調べます。

```typescript
test('本番用は、データを残し、削除も止める', () => {
  prod.data.hasResource('AWS::DynamoDB::GlobalTable', {
    DeletionPolicy: 'Retain',
    UpdateReplacePolicy: 'Retain',
    Properties: {
      Replicas: [
        Match.objectLike({
          DeletionProtectionEnabled: true,
          PointInTimeRecoverySpecification: { PointInTimeRecoveryEnabled: true },
        }),
      ],
    },
  });
```

`Match.objectLike` は、「書いた項目だけを見る」という意味です。本番用で、だれかが `RETAIN` を外したら、このテストが止めてくれます。

## 7. 開発用をデプロイする

```bash
npx cdk deploy "MikazukiDev/*"
```

`"MikazukiDev/*"` は、「`MikazukiDev` の中の全部」という意味です。`Data`、`Api` の順に作られます。権限の確認が、スタックごとに出ます。

本を入れて、`MikazukiDev-Api.ApiUrl` を開きます。スタックの名前が変わったことに気をつけてください。

```bash
python ../tools/books.py put --stack MikazukiDev-Data
```

ページに「環境：**dev**」と出ていれば成功です。

## 8. スタックをまたぐ参照

API のスタックは、別のスタックにある表の名前を、どうやって知るのでしょうか。テンプレートを見てみます。

```bash
npx cdk synth "MikazukiDev/Api"
```

`Environment` のところを探してください。

```yaml
      Environment:
        Variables:
          TABLE_NAME:
            Fn::ImportValue: MikazukiDev-Data:ExportsOutputRefBooks8C439C9007C4FC40
```

データのスタックの側には、同じ名前の **Export**（書き出し）が、自動でできています（`npx cdk synth "MikazukiDev/Data"` の `Outputs` で見られます）。

![スタックをまたぐ参照](../images/cross-stack.svg)

### 強い参照：守られるが、外しにくい

`Fn::ImportValue` は **強い参照** です。だれかが使っている間、CloudFormation は、元の Export を **変えることも消すことも断ります**。試しに、データのスタックだけを消そうとしてみましょう。

```bash
npx cdk destroy "MikazukiDev/Data"
```

消す対象として、`MikazukiDev/Api` と `MikazukiDev/Data` の **両方** が表示されるはずです。CDK も、「データを使っている API を先に消さないといけない」と知っているからです。ここでは **`n`** と答えて、やめてください。

困るのは、**参照をやめるとき** です。たとえば、API が表紙のバケットを使わなくなったとします。コードから消してデプロイすると、次の順番で失敗します。

1. CDK は、もう使われていない Export を、データのスタックのテンプレートから消す
2. データのスタックが先にデプロイされる。でも、**AWS にある古い API のスタック** は、まだその Export を使っている
3. `Export MikazukiDev-Data:… cannot be deleted as it is in use by MikazukiDev-Api` というエラーになる

お互いに相手を待つ、この状態は **deadly embrace**（死の抱擁）と呼ばれます。直し方は、**2 回に分ける** ことです。

1. API の側から使うのをやめる。同時に、データのスタックに `this.exportValue(this.covers.bucketName);` のように書き、Export だけを **わざと残す** → デプロイ
2. `exportValue` の行を消す → デプロイ

（バケットの ARN も使われていたら、`exportValue(this.covers.bucketArn)` も要ります。）

### 弱い参照：外しやすいが、守られない

2026 年に、**弱い参照** が加わりました。`Fn::GetStackOutput` は、デプロイのときに相手のスタックの出力を **読むだけ** で、相手をしばりません。テンプレートがどう変わるか、見てみましょう（synth だけなので、AWS は変わりません）。

```bash
npx cdk synth "MikazukiDev/Api" -c "@aws-cdk/core:defaultCrossStackReferences=weak"
```

```yaml
          TABLE_NAME:
            Fn::GetStackOutput:
              StackName: MikazukiDev-Data
              OutputName: PublishOutputRefBooks8C439C90DC7CAD3A
              Region: ap-northeast-1
```

| | 強い参照（`Fn::ImportValue`） | 弱い参照（`Fn::GetStackOutput`） |
|---|---|---|
| 元を消す・変える | **断られる** | できてしまう |
| 元の値が変わったとき | そもそも変えられない | 使う側を **デプロイし直すまで**、古い値のまま |
| 参照をやめるとき | 2 回以上に分けてデプロイ | 1 回でよい |
| 別のリージョン・アカウント | そのままではできない | できる |

> [!IMPORTANT]
> この教材の `cdk.json` には、`"@aws-cdk/core:defaultCrossStackReferences": "strong"` と書いて、強い参照を選んでいます。まず「守られる」動きと、外し方を知ってほしいからです。執筆時点の CDK が **すすめている設定は `weak`** で、新しく `cdk init` で作るプロジェクトでは、最初から `weak` になります。すでに動いている強い参照を弱くするときは、いきなり `weak` にせず、`"both"`（両方）にして全部デプロイしてから、`weak` にします。

## 9. 本番用をデプロイする

まず、差分（今回は全部が新しい）を見ます。

```bash
npx cdk diff "MikazukiProd/*"
npx cdk deploy "MikazukiProd/*"
python ../tools/books.py put --stack MikazukiProd-Data
```

`MikazukiProd-Api.ApiUrl` を開くと、「環境：**prod**」のページが出ます。

コンソールで、守りが付いていることを確かめましょう。

| 場所 | 見るところ |
|---|---|
| **CloudFormation** → `MikazukiProd-Data` → スタックの情報 | **終了保護** が有効 |
| **DynamoDB** → テーブル → `MikazukiProd-Data-Books…` → 追加の設定 | **削除保護** がオン |
| 同じ表の **バックアップ** | **ポイントインタイムリカバリ** がオン |

開発用の表では、どちらもオフです。**同じコードから、守りの強さだけが違う環境** ができました。

> [!NOTE]
> 本番で「先に開発用で試し、問題がなければ本番用へ」という流れを自動にするのが **CI/CD** です。[GitHub Actions で自動デプロイする教材](../../github-actions-cicd/README.md) で扱います。

## 10. 見本と見比べる

`work/` の `bin/`・`lib/`・`test/` が、`infra/` と同じになっているはずです。

```bash
git diff --no-index lib ../infra/lib
git diff --no-index bin ../infra/bin
```

---

## ✅ チェックリスト

- [ ] `MikazukiBooks` を消してから、4 つの新しいスタックを作った
- [ ] `npx cdk list` で、4 つのスタックが出た
- [ ] テストが全部 `passed` になった
- [ ] dev と prod の両方のページを開き、環境の表示が違うのを見た
- [ ] `Fn::ImportValue` と `Fn::GetStackOutput` を、テンプレートで見比べた
- [ ] 本番用の表の、削除保護と PITR を確かめた

## 💡 考えてみよう

- 店長から「お客さんに見せる前に、最後の確認をする **検証用（staging）** の環境もほしい」と言われました。どのファイルを、どう変えますか。
- `prodConfig` の `protectData` を `false` にして、デプロイする人がいたら、どうなるでしょうか。だれが気づくでしょうか。

<details>
<summary>解答例</summary>

- `lib/env-config.ts` に `stagingConfig` を足し、`bin/app.ts` に `new BooksStage(app, 'MikazukiStaging', { env, config: stagingConfig });` を 1 行足します。Stack や部品のコードは **変えません**。テストの `describe.each` にも 1 行足します。
- テストの「本番用は、データを残し、削除も止める」が失敗するので、`npx jest` を実行していれば気づけます。テストを飛ばしてデプロイすると、守りが外れます。だから、**テストを通らないとデプロイできない** 仕組み（CI/CD）が大事になります。

</details>

## 📝 SAA 試験のポイント

- 開発用と本番用は、**AWS アカウントを分ける** のが基本（AWS Organizations で管理する）。
- CloudFormation の **エクスポートとインポート**（`Fn::ImportValue`）は、同じアカウント・同じリージョンの中だけ。使われているエクスポートは消せない。
- **終了保護**（Termination protection）は、スタックを誤って消すのを防ぐ。
- **DynamoDB のポイントインタイムリカバリ** は、最大 35 日前までの好きな時点に戻せる。戻す先は **新しい表**。
- データの層とアプリの層を、**別のスタック** に分けると、更新の影響を小さくできる。

[← 06 部品とテスト](06-constructs-tests.md) ｜ [目次](../README.md) ｜ [次へ：08 運用 →](08-operations.md)
