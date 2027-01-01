# 06 部品とテスト：自作の Construct と、Jest

[← 05 安全な更新](05-safe-updates.md) ｜ [目次](../README.md) ｜ [次へ：07 環境分け →](07-environments.md)

## この章のゴール

- Lambda・ログ・HTTP API を、**自作の部品**（Construct）`BookApi` にまとめた
- 部品にまとめると論理 ID が変わることを、diff で確かめてからデプロイした
- **細かい検査**（assertions）と **スナップショット** の 2 種類のテストを書き、`npx jest` で動かした
- わざとコードを壊して、テストが **デプロイの前に** 気づく様子を見た

この章の終わりの形は、`steps/06-constructs/` にあります。

---

> [!NOTE]
> 料金：この章で増えるリソースはありません。テストは手元の PC だけで動き、AWS にはつながらないので **0 円** です。

コマンドは `work/` フォルダで実行します。

## 1. なぜ部品にまとめるのか

`lib/books-stack.ts` は、100 行に近づいてきました。07 章では、同じ API を開発用と本番用に **2 つ** 作ります。コードをコピーして増やすと、片方だけ直し忘れます。そこで、API のところを 1 つの部品にまとめ、**設定だけを変えて使い回せる** ようにします。

![自作の部品（Construct）にまとめる](../images/book-api-construct.svg)

どこまでを部品に入れるかは、05 章で学んだ「状態を持つか」で決めます。

| | リソース | この章での扱い |
|---|---|---|
| 状態を **持つ** | 表（`Books`）・バケット（`Covers`） | **動かさない**。動かすと論理 ID が変わり、データが消える |
| 状態を **持たない** | Lambda・HTTP API | 部品に移す。作り直しになってもよい |

（ロググループには古いログが入っているので、移すと消えます。練習用なので、今回は気にせず移します。）

## 2. BookApi を書く

`work/lib/book-api.ts` を **新しく** 作り、次のコードを入れます。

```typescript
import * as path from 'path';
import * as cdk from 'aws-cdk-lib';
import * as apigwv2 from 'aws-cdk-lib/aws-apigatewayv2';
import { HttpLambdaIntegration } from 'aws-cdk-lib/aws-apigatewayv2-integrations';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as s3 from 'aws-cdk-lib/aws-s3';
import { Construct } from 'constructs';

const LAMBDA_DIR = path.join(__dirname, '../lambda/book_api');

// ① この部品を使う人が渡すもの（? が付いたものは、省略できる）
export interface BookApiProps {
  readonly table: dynamodb.TableV2;
  readonly covers: s3.Bucket;
  readonly stageLabel: string;
  readonly memorySize?: number;
  readonly logRetention?: logs.RetentionDays;
  readonly rateLimit?: number;
}

/** 「おすすめ本」API の部品：Lambda・ログ・HTTP API をひとまとめにしたもの */
export class BookApi extends Construct {
  // ② 部品の外から見える値
  public readonly url: string;
  public readonly handler: lambda.Function;

  constructor(scope: Construct, id: string, props: BookApiProps) {
    super(scope, id);

    const rateLimit = props.rateLimit ?? 10;

    // ③ Lambda と、そのログ
    this.handler = new lambda.Function(this, 'Function', {
      runtime: lambda.Runtime.PYTHON_3_13,
      architecture: lambda.Architecture.ARM_64,
      handler: 'app.handler',
      code: lambda.Code.fromAsset(LAMBDA_DIR),
      memorySize: props.memorySize ?? 256,
      timeout: cdk.Duration.seconds(10),
      logGroup: new logs.LogGroup(this, 'Logs', {
        retention: props.logRetention ?? logs.RetentionDays.ONE_WEEK,
        removalPolicy: cdk.RemovalPolicy.DESTROY,
      }),
      environment: {
        TABLE_NAME: props.table.tableName,
        COVERS_BUCKET: props.covers.bucketName,
        STAGE_LABEL: props.stageLabel,
      },
    });

    // ④ 読むための権限だけを渡す
    props.table.grants.readData(this.handler);
    props.covers.grants.read(this.handler);

    // ⑤ インターネットからの入り口
    const api = new apigwv2.HttpApi(this, 'HttpApi', { createDefaultStage: false });
    const stage = api.addStage('Stage', {
      stageName: '$default',
      autoDeploy: true,
      throttle: { rateLimit, burstLimit: rateLimit * 2 },
    });
    const integration = new HttpLambdaIntegration('Integration', this.handler);
    for (const routePath of ['/', '/books', '/books/{bookId}', '/recommend']) {
      api.addRoutes({ path: routePath, methods: [apigwv2.HttpMethod.GET], integration });
    }
    this.url = stage.url;
  }
}
```

| 番号 | 解説 |
|---|---|
| ① | この部品に渡してもらう設定の約束です。`table`・`covers`・`stageLabel` は必ず要ります。`?` の付いた 3 つは、省略できます |
| ② | `public readonly` を付けた値は、部品の外から `bookApi.url` のように使えます。**外に見せるものだけ** を、ここに書きます |
| ③ | `props.memorySize ?? 256` は「渡されなければ 256」。部品の中の ID は `'Function'`・`'Logs'` のように短くできます。パスに `BookApi/` が付くので、ほかとぶつかりません |
| ④ | 権限も部品の中で付けます。使う人は、**権限のことを忘れていても安全** です |
| ⑤ | 04 章と同じ HTTP API。`burstLimit` は、`rateLimit` の 2 倍と決めました |

Stack とよく似ていますが、`extends Construct` になっています。Construct は、**どこにでもつなげる部品** です。デプロイの単位にはなりません。

> [!TIP]
> 部品の中の **いちばん大事なリソース** の ID を `'Default'` にすると、論理 ID の計算で無視されます。「すでに動いているリソースを、後から部品で包みたい」ときに、論理 ID を変えずに済む方法です。

## 3. Stack から使う

`work/lib/books-stack.ts` を、次のように書き換えます。`apigwv2` などの `import` が減り、④⑤⑥ が 1 行になります。

```typescript
import * as path from 'path';
import * as cdk from 'aws-cdk-lib';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as s3 from 'aws-cdk-lib/aws-s3';
import * as s3deploy from 'aws-cdk-lib/aws-s3-deployment';
import { Construct } from 'constructs';
import { BookApi } from './book-api';

// アセット（一緒に送るファイル）の場所
const COVERS_DIR = path.join(__dirname, '../assets/covers');

export class BooksStack extends cdk.Stack {
  constructor(scope: Construct, id: string, props?: cdk.StackProps) {
    super(scope, id, props);

    // ① 本の表紙を入れるバケット（非公開）
    const covers = new s3.Bucket(this, 'Covers', {
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      enforceSSL: true,
      removalPolicy: cdk.RemovalPolicy.DESTROY,
      autoDeleteObjects: true,
    });

    // ② 本のデータを入れる表
    const table = new dynamodb.TableV2(this, 'Books', {
      partitionKey: { name: 'bookId', type: dynamodb.AttributeType.STRING },
      billing: dynamodb.Billing.onDemand(),
      removalPolicy: cdk.RemovalPolicy.DESTROY,
    });

    // ③ 手元の表紙の画像を、デプロイのたびにバケットへ送る
    new s3deploy.BucketDeployment(this, 'UploadCovers', {
      sources: [s3deploy.Source.asset(COVERS_DIR)],
      destinationBucket: covers,
      logGroup: new logs.LogGroup(this, 'UploadCoversLogs', {
        retention: logs.RetentionDays.ONE_WEEK,
        removalPolicy: cdk.RemovalPolicy.DESTROY,
      }),
    });

    // ④〜⑥ Lambda・ログ・HTTP API は、自作の部品にまとめた
    const bookApi = new BookApi(this, 'BookApi', { table, covers, stageLabel: 'practice' });

    // ⑦ デプロイの後に画面へ出す値
    new cdk.CfnOutput(this, 'CoversBucketName', { value: covers.bucketName });
    new cdk.CfnOutput(this, 'BooksTableName', { value: table.tableName });
    new cdk.CfnOutput(this, 'ApiUrl', { value: bookApi.url });
  }
}
```

`{ table, covers, stageLabel: 'practice' }` の `table` は、`table: table` を短くした書き方です。

## 4. diff を見てからデプロイする

```bash
npx cdk diff
```

`Resources` のところを、短くまとめるとこうなります。

```text
[-] AWS::Logs::LogGroup MikazukiBooks/BookApiLogs … destroy
[-] AWS::Lambda::Function MikazukiBooks/BookApiFunction … destroy
[-] AWS::ApiGatewayV2::Api MikazukiBooks/BookHttpApi … destroy
…
[+] AWS::Logs::LogGroup MikazukiBooks/BookApi/Logs …
[+] AWS::Lambda::Function MikazukiBooks/BookApi/Function …
[+] AWS::ApiGatewayV2::Api MikazukiBooks/BookApi/HttpApi …
…
```

`[-]` がたくさん出ました。05 章で学んだとおり、確かめるのは次の 2 つです。

1. **`AWS::DynamoDB::GlobalTable` と `AWS::S3::Bucket` が、`[-]` に入っていないか** → 入っていないので、データは無事です
2. 消えて困るものはないか → HTTP API が作り直しになるので、**URL が変わります**

> [!WARNING]
> 本番で URL が変わると、利用者が困ります。本番では、**独自ドメイン** を付けて、中の API が変わっても入り口の名前が変わらないようにするか、05 章の守り方（論理 ID の固定など）を使います。

納得したら、デプロイします。

```bash
npx cdk deploy
```

`Outputs` の新しい `ApiUrl` を、ブラウザで開いてください。本は 6 冊のままです。古い URL は、もう使えません。

## 5. テストの 1 つ目：細かい検査

CDK のテストは、**できあがったテンプレートを調べる** テストです。AWS には何も作りません。道具は、`aws-cdk-lib` に入っている **assertions** と、JavaScript でよく使われるテストの道具 **Jest**（ジェスト）です。どちらも、02 章の `npm install` で入っています。

`work/test/` フォルダを作り、`work/test/books-stack.test.ts` に、次のコードを入れます。

```typescript
import * as cdk from 'aws-cdk-lib';
import { Match, Template } from 'aws-cdk-lib/assertions';
import { BooksStack } from '../lib/books-stack';

// ① アプリを組み立てて、できたテンプレートを取り出す（AWS にはつながない）
const app = new cdk.App();
const stack = new BooksStack(app, 'TestStack');
const template = Template.fromStack(stack);

// ② 決まりごとの検査：表紙のバケットは公開しない
test('表紙のバケットは、公開アクセスを全部止めている', () => {
  template.hasResourceProperties('AWS::S3::Bucket', {
    PublicAccessBlockConfiguration: {
      BlockPublicAcls: true,
      BlockPublicPolicy: true,
      IgnorePublicAcls: true,
      RestrictPublicBuckets: true,
    },
  });
});

// ③ 権限の検査：API の Lambda は、表に書き込めない
test('API の Lambda に、書き込みや削除の権限がない', () => {
  const policies = template.findResources('AWS::IAM::Policy', {
    Properties: { Roles: [{ Ref: Match.stringLikeRegexp('^BookApi') }] },
  });
  const text = JSON.stringify(policies);
  expect(Object.keys(policies)).toHaveLength(1);
  expect(text).toContain('dynamodb:GetItem');
  expect(text).not.toMatch(/dynamodb:(\*|Put|Update|Delete|BatchWrite)/);
  expect(text).not.toMatch(/s3:(\*|Put|Delete)/);
});

// ④ 置き換え事故の検査：データを持つものの論理 ID が変わっていない
test('表とバケットの論理 ID が変わっていない', () => {
  expect(Object.keys(template.findResources('AWS::DynamoDB::GlobalTable'))).toEqual(['Books8C439C90']);
  expect(Object.keys(template.findResources('AWS::S3::Bucket'))).toEqual(['Covers71886580']);
});

// ⑤ 数の検査：ルートは 4 つで、全部 GET
test('ルートは 4 つで、全部 GET', () => {
  const routes = Object.values(template.findResources('AWS::ApiGatewayV2::Route'));
  const keys = routes.map((route) => route.Properties.RouteKey as string).sort();
  expect(keys).toEqual(['GET /', 'GET /books', 'GET /books/{bookId}', 'GET /recommend']);
});
```

| 番号 | 解説 |
|---|---|
| ① | `cdk synth` と同じことを、テストの中で行います。`template` に、できたテンプレートが入ります |
| ② | `hasResourceProperties(種類, 設定)` は、「この設定を持つリソースが、**少なくとも 1 つある**」ことを調べます。書いた項目だけを見て、ほかの項目は気にしません |
| ③ | `BookApi` で始まるロールのポリシーを取り出し、書き込みの操作の名前が **入っていない** ことを調べます。`toMatch` の `/…/` は、文字のパターン（正規表現）です |
| ④ | **05 章の事故を防ぐテスト** です。論理 ID を、文字のまま書いておきます |
| ⑤ | `RouteKey` を集めて、4 つの GET だけであることを調べます。だれかが `POST` を足したら気づけます |

実行します。

```bash
npx jest
```

```text
PASS test/books-stack.test.ts

Test Suites: 1 passed, 1 total
Tests:       4 passed, 4 total
```

> [!NOTE]
> 最初の 1 回は、10 秒以上かかることがあります。`A worker process has failed to exit gracefully …` という注意が出ることもありますが、`passed` になっていれば問題ありません。

### わざと壊してみる

デプロイせずに、次の 2 つを順番に試します。

**その 1**：`lib/books-stack.ts` の `'Books'` を、`'BookTable'` に変えて、`npx jest` を実行します。

```text
  ● 表とバケットの論理 ID が変わっていない

      Array [
    -   "Books8C439C90",
    +   "BookTable6A58FE8A",
      ]
```

「表が作り直しになる変更」に、**デプロイの前に** 気づけました。元に戻します。

**その 2**：`lib/book-api.ts` の `readData` を、`readWriteData` に変えて、`npx jest` を実行します。

```text
  ● API の Lambda に、書き込みや削除の権限がない

    Expected pattern: not /dynamodb:(\*|Put|Update|Delete|BatchWrite)/
```

権限を広げすぎたことに気づけました。こちらも元に戻し、もう一度 `npx jest` が全部 `passed` になることを確かめます。

## 6. テストの 2 つ目：スナップショット

**スナップショット** は、テンプレートを丸ごと保存しておき、次から **前と同じか** を比べるテストです。`work/test/snapshot.test.ts` を作ります。

```typescript
import * as cdk from 'aws-cdk-lib';
import { Template } from 'aws-cdk-lib/assertions';
import { BooksStack } from '../lib/books-stack';

// ① アセットのハッシュ（64 文字の名前）は、中身が変わるたびに変わるので、決まった文字に置き換える
expect.addSnapshotSerializer({
  test: (value) => typeof value === 'string' && /^[0-9a-f]{64}\.zip$/.test(value),
  print: () => '"<asset>.zip"',
});

// ② 前に保存したテンプレートと、丸ごと比べる
test('テンプレートが、前に保存したものと同じ', () => {
  const stack = new BooksStack(new cdk.App(), 'TestStack');
  expect(Template.fromStack(stack).toJSON()).toMatchSnapshot();
});
```

① は、アセットの名前（ハッシュ）を決まった文字に置き換える工夫です。これがないと、`app.py` のことばを 1 つ直すたびに、テストが失敗します。

```bash
npx jest
```

1 回目は `1 snapshot written` と出て、`test/__snapshots__/snapshot.test.ts.snap` ができます。これも **コードと一緒に Git に入れるファイル** です。もう一度実行すると、`1 snapshot passed` のように、比べた結果が出ます。

`lib/book-api.ts` の `cdk.Duration.seconds(10)` を `seconds(15)` に変えて、実行してみましょう。テストが失敗し、変わったところ（`"Timeout"` の行）が表示されます。

- **思いがけない変更** なら → コードを直す
- **わざとした変更** なら → `npx jest -u` で、スナップショットを新しくする（`-u` は update）

確かめたら、`10` に戻します。

> [!CAUTION]
> 失敗するたびに、中身を見ずに `-u` を付けるのは、火災報知器を止めるのと同じです。**差を読んでから** 更新します。

### 2 つのテストの使い分け

| | 細かい検査 | スナップショット |
|---|---|---|
| 調べること | 決めた項目だけ | 全部 |
| 書く手間 | 決まりごとに 1 つずつ | 数行だけ |
| 失敗したとき | **何の決まりを破ったか** がわかる | 「どこかが変わった」とわかる |
| CDK の版を上げたとき | ほとんど影響を受けない | 失敗しやすい（中身を見て `-u`） |
| 向いている使い方 | 守るべき決まり（公開しない・権限・論理 ID） | コードを整理したときに「結果が同じ」と確かめる |

**主役は細かい検査** です。スナップショットは、思いがけない変化に気づくための補助として使います。

> [!TIP]
> テストは「設定が正しいか」を調べるだけで、「**本当に動くか**」は調べません。デプロイした後に URL を開いて確かめる作業は、やはり必要です。

---

## ✅ チェックリスト

- [ ] `lib/book-api.ts` を作り、`BookApi` を Stack から使った
- [ ] diff で、表とバケットが `[-]` に入っていないことを確かめてからデプロイした
- [ ] 新しい `ApiUrl` で、6 冊の本が見えた
- [ ] 細かい検査が 4 つ、スナップショットが 1 つ、`passed` になった
- [ ] わざと壊して、テストが失敗するのを見て、元に戻した

## 💡 考えてみよう

- ④ のテストで、論理 ID を `'Books8C439C90'` と直接書かずに、「表が 1 つある」とだけ調べたら、05 章の事故を防げるでしょうか。
- もし `Books` の表も `BookApi` の中に入れていたら、この章のデプロイで何が起きていたでしょうか。

<details>
<summary>解答例</summary>

- 防げません。名前を変えても、「古い表が 1 つ消えて、新しい表が 1 つできる」ので、**数は 1 つのまま** だからです。論理 ID そのものを書いておくことに意味があります。
- パスが `MikazukiBooks/BookApi/Books/…` に変わるので、論理 ID も変わります。表は作り直しになり、6 冊のデータが消えていました。

</details>

## 📝 SAA 試験のポイント

- CloudFormation で部品を使い回す方法には、**ネストされたスタック**（スタックの中のスタック）や **モジュール** がある。CDK の Construct は、テンプレートを作る前の段階で部品にまとめる。
- **最小権限** は、仕組みで確かめる（コードのテスト・IAM Access Analyzer・AWS Config など）。
- 状態を持つもの（データベース・ストレージ）と、持たないもの（アプリ）を **分けて考える** と、更新や復旧がしやすい。
- API の URL を変えないためには、**カスタムドメイン名**（Route 53・ACM と組み合わせる）。

[← 05 安全な更新](05-safe-updates.md) ｜ [目次](../README.md) ｜ [次へ：07 環境分け →](07-environments.md)
