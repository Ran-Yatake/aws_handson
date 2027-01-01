# 03 最初のスタック：synth・deploy・diff

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 API を育てる →](04-api.md)

## この章のゴール

- S3 のバケットを 1 つ書き、`cdk synth` で **テンプレート** を見て、コードとの対応がわかった
- **L1・L2・L3** の違いを言える
- **bootstrap** が何を作るかを説明でき、`cdk deploy` で最初のスタックができた
- 設定を変えて `cdk diff` を読み、**何が増えて、何が変わるか** を、デプロイの前に言えた
- **トークン** と `CfnOutput` の役割がわかった

この章の終わりの形は、`steps/03-first-stack/` にあります。

---

> [!NOTE]
> 料金：S3 のバケットは、置いたデータの量と、読み書きの回数で課金されます。この章で作るものは **ほぼ 0 円** です。時間課金のものはありません。

## 1. work フォルダの中を見る

`work/` が、あなたのプロジェクトです。ターミナルで移動します。

```bash
cd work
```

| ファイル | 役割 |
|---|---|
| `cdk.json` | CDK への指示。**どうやってコードを動かすか** が書いてある |
| `bin/app.ts` | 入り口。App を作り、Stack をつなぐ |
| `lib/books-stack.ts` | Stack の中身。**これから書くところ** |
| `lambda/book_api/app.py` | Lambda のプログラム（04 章で使う） |
| `assets/covers/` | 表紙の画像（04 章で使う） |

`cdk.json` の最初の行を見てください。

```json
"app": "npx ts-node --prefer-ts-exts bin/app.ts",
```

`npx cdk 〇〇` と打つと、CDK は **この命令を実行** します。つまり CDK のコードは、「実行すると、テンプレートを書き出すプログラム」です。`ts-node` は、TypeScript をその場で実行する道具で、**動かす前に型の間違いも調べてくれます**。

> [!NOTE]
> 執筆時点の `cdk init` で作る新しいプロジェクトでは、`ts-node` の代わりに `tsx` という速い道具を使います（型の検査は `npx tsc` で別に行います）。書くコードは同じです。ほかに `cdk.json` にある `"versionReporting": false` は、テンプレートを読みやすくするための設定（CDK の利用状況を記録する部品を入れない）です。

次に `bin/app.ts` です。

```typescript
// ① App：いちばん外側の入れ物。コード全体で 1 つだけ作ります
const app = new cdk.App();

// ② Stack：CloudFormation のスタック 1 つ分。2 番目の引数がスタックの名前になります
new BooksStack(app, 'MikazukiBooks', {
  // ③ どのアカウントの、どのリージョンに作るか。アカウントは、いまの CLI の認証情報から決まります
  env: { account: process.env.CDK_DEFAULT_ACCOUNT, region: 'ap-northeast-1' },
  description: 'CDK basics: book recommendation API',
});

// ④ 全部のリソースに同じタグを付けます（後片付けのときに探しやすくなります）
cdk.Tags.of(app).add('Project', 'cdk-basics');
```

| 番号 | 解説 |
|---|---|
| ① | いちばん外側の入れ物を作ります |
| ② | スタックを 1 つ作り、App につなぎます。`'MikazukiBooks'` が、CloudFormation のスタックの名前になります |
| ③ | `env` は、デプロイ先です。`CDK_DEFAULT_ACCOUNT` には、CDK がいまの認証情報のアカウント ID を入れてくれます。**アカウント ID をコードに書かずに済みます** |
| ④ | `Tags.of(app)` は、「この下につながっている部品の全部に、このタグを付ける」という意味です |

## 2. バケットを 1 つだけ書く

`work/lib/books-stack.ts` を開き、次のように書き換えます。増えるのは、2 行目の `import` と、`new s3.Bucket(…)` の 1 行だけです。

```typescript
import * as cdk from 'aws-cdk-lib';
import * as s3 from 'aws-cdk-lib/aws-s3';
import { Construct } from 'constructs';

export class BooksStack extends cdk.Stack {
  constructor(scope: Construct, id: string, props?: cdk.StackProps) {
    super(scope, id, props);

    new s3.Bucket(this, 'Covers');
  }
}
```

## 3. synth：テンプレートを見る

```bash
npx cdk synth
```

`synth` は、コードを実行して、CloudFormation のテンプレートを作るコマンドです。**AWS には何も作りません**。

```yaml
Description: "CDK basics: book recommendation API"
Resources:
  Covers71886580:
    Type: AWS::S3::Bucket
    Properties:
      Tags:
        - Key: Project
          Value: cdk-basics
    UpdateReplacePolicy: Retain
    DeletionPolicy: Retain
    Metadata:
      aws:cdk:path: MikazukiBooks/Covers/Resource
Parameters:
  BootstrapVersion:
    Type: AWS::SSM::Parameter::Value<String>
    Default: /cdk-bootstrap/hnb659fds/version
    …
```

| テンプレートの場所 | 意味 |
|---|---|
| `Covers71886580` | **論理 ID**。construct ID の `Covers` に、パスから計算した文字（ハッシュ）が付いたもの |
| `Type: AWS::S3::Bucket` | リソースの種類 |
| `Tags` | `bin/app.ts` の ④ で付けたタグ |
| `DeletionPolicy: Retain` | スタックを消しても、**バケットは残す**。何も書かなかったのに付いている、CDK の安全な初期値 |
| `aws:cdk:path` | CDK の中での道すじ（パス）。エラーを調べるときの手がかりになる |
| `BootstrapVersion` | この後の「bootstrap」が済んでいるかを、確かめるための仕掛け |

> [!TIP]
> できたテンプレートは、`cdk.out/MikazukiBooks.template.json` にも保存されています。`cdk.out/` は、いつでも作り直せるので、消えてもかまいません。Git にも入れません。

> [!NOTE]
> 最後に `86 feature flags are not configured. Run 'cdk flags --unstable=flags' to learn more.` のように出ることがあります。**feature flag** は、「CDK の新しい動き方を使うかどうか」のスイッチです。`cdk init` で作ったプロジェクトには、おすすめの設定が最初から `cdk.json` に並びます。この教材では、`cdk.json` を短くするために並べていません。お知らせなので、そのまま進んでかまいません。

## 4. L1・L2・L3：部品の 3 つのレベル

![部品の 3 つのレベル](../images/l1-l2-l3.svg)

`s3.Bucket` は **L2** と呼ばれる部品です。CDK の部品には、3 つのレベル（L は Level か Layer の頭文字）があります。

| レベル | 見分け方 | 例 |
|---|---|---|
| **L1** | 名前が **`Cfn`** で始まる | `s3.CfnBucket`。CloudFormation と 1 対 1 |
| **L2** | `Cfn` が付かない、ふつうの部品 | `s3.Bucket`。安全な初期値と、便利な道具付き |
| **L3** | 名前に Pattern・Service などが入ることが多い。いくつもの L2 の集まり | `ecs_patterns.ApplicationLoadBalancedFargateService` |

違いを、目で確かめましょう。`new s3.Bucket(this, 'Covers');` の上に、1 行足します。

```typescript
    new s3.CfnBucket(this, 'RawBucket');
    new s3.Bucket(this, 'Covers');
```

もう一度 `npx cdk synth` を実行すると、2 つのバケットが並びます。

```yaml
  RawBucket:
    Type: AWS::S3::Bucket
    Properties:
      Tags: …
    Metadata:
      aws:cdk:path: MikazukiBooks/RawBucket
  Covers71886580:
    Type: AWS::S3::Bucket
    Properties:
      Tags: …
    UpdateReplacePolicy: Retain
    DeletionPolicy: Retain
    Metadata:
      aws:cdk:path: MikazukiBooks/Covers/Resource
```

L1 の `RawBucket` には、`DeletionPolicy: Retain` が **付いていません**。L1 は「書いたことだけ」が、そのままテンプレートになります。L2 は「うっかりデータを消さない」などの **気づかい** を足してくれます。

> [!IMPORTANT]
> **基本は L2 を使います**。L1 は、L2 にまだない新しい設定を使いたいときなどに使います。L2 を使いながら、一部だけ L1 の設定を直す方法（エスケープハッチ）もあり、05 章で 1 つ使います。

確かめたら、**`new s3.CfnBucket(this, 'RawBucket');` の行は消してください**。

## 5. bootstrap：最初の 1 回だけの準備

`cdk deploy` は、テンプレートや zip ファイルを、いったん AWS の中の置き場所に送ります。その置き場所などを用意するのが **bootstrap**（ブートストラップ：最初の準備）です。**アカウントとリージョンの組み合わせごとに、1 回だけ** 行います。

```bash
npx cdk bootstrap
```

`✅  Environment aws://…/ap-northeast-1 bootstrapped` のように出れば OK です。ほかの教材ですでに済んでいる人が、もう一度実行しても問題ありません（`no changes` と出るか、新しい形に更新されます）。

> [!NOTE]
> `work/` で実行すると、`bin/app.ts` の `env`（東京）に対して準備されます。

コンソールの **CloudFormation** を開くと、`CDKToolkit` というスタックができています。中身は、おもに次のものです。

| 作られるもの | 何に使うか |
|---|---|
| S3 のバケット（`cdk-hnb659fds-assets-…`） | テンプレートと、アセット（zip など）の置き場所 |
| ECR のリポジトリ | コンテナイメージの置き場所（この教材では使わない） |
| **IAM ロール 5 つ** | デプロイ・ファイルの送信・調べもの などの役割ごとのロール |
| SSM パラメータ | 準備用スタックのバージョンの番号 |

> [!WARNING]
> 5 つのロールのうち、CloudFormation が使うロール（`…cfn-exec-role…`）には、既定で **AdministratorAccess** が付きます。CDK で何でも作れるようにするためです。本番のアカウントでは、`npx cdk bootstrap --cloudformation-execution-policies <ポリシーの ARN>` で、**使うサービスだけに絞る** ことを考えます。学習用のアカウントでは、既定のままで進めます。

> [!TIP]
> `CDKToolkit` は、この教材集のほかの教材でも使います。**後片付けでも消さずに残して** かまいません。バケットに置かれるファイルは小さいので、料金はほとんどかかりません。

## 6. デプロイの前に、消し方を決める

いまのコードのままデプロイすると、後でスタックを消しても、バケットが残ります（`Retain`）。練習では、残ってほしくありません。`work/lib/books-stack.ts` の `new s3.Bucket(…)` を、次のように書き換えます。

```typescript
    // ① 本の表紙を入れるバケット（非公開）
    const covers = new s3.Bucket(this, 'Covers', {
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      removalPolicy: cdk.RemovalPolicy.DESTROY,
    });

    // ② デプロイの後に画面へ出す値
    new cdk.CfnOutput(this, 'CoversBucketName', { value: covers.bucketName });
```

| 設定 | 意味 |
|---|---|
| `blockPublicAccess: BLOCK_ALL` | 公開アクセスを全部止める。新しいバケットは、書かなくても止まっているが、**コードに書いておくと、意図が伝わり、テストもできる**（06 章） |
| `removalPolicy: DESTROY` | スタックから外れたら、バケットも消す |
| `CfnOutput` | デプロイの後に知りたい値を、画面とスタックの「出力」に出す |

**`RemovalPolicy`**（リムーバルポリシー：取り除くときの方針）は、データを持つものには必ず考えたい設定です。

| 値 | スタックから外れたとき | 向いている場面 |
|---|---|---|
| `RETAIN` | 本物を **残す**（CloudFormation の管理から外れるだけ） | 本番のデータ。S3 と DynamoDB の既定 |
| `DESTROY` | 本物も **消す** | 練習・開発用 |
| `SNAPSHOT` | スナップショット（写し）を取ってから消す | RDS や EBS など、対応しているもの |

### デプロイする

```bash
npx cdk deploy
```

1〜2 分で、次のように表示されます（`…` の部分は、人によって違います）。

```text
 ✅  MikazukiBooks

✨  Deployment time: 40.12s

Outputs:
MikazukiBooks.CoversBucketName = mikazukibooks-covers71886580-…
Stack ARN:
arn:aws:cloudformation:ap-northeast-1:123456789012:stack/MikazukiBooks/…
```

コンソールの **CloudFormation** → `MikazukiBooks` を開き、次のタブを見てみましょう。

| タブ | 見るところ |
|---|---|
| **イベント** | いつ、何を、どの順で作ったか。失敗したときは、ここに理由が出る |
| **リソース** | 論理 ID と、**物理 ID**（本物の名前）の対応 |
| **出力** | `CfnOutput` に書いた値 |
| **テンプレート** | 最後にデプロイしたテンプレート |

バケットの名前は、`mikazukibooks-covers71886580-` の後ろに、AWS が付けた文字が続いています。**名前をコードで決めなかったから** です。

> [!TIP]
> **物理的な名前は、決めないほうが安全です**。名前を決めてしまうと、作り直しが必要な変更のときに「同じ名前のものが、もうある」と失敗します。同じスタックを 2 つ作ることもできません。ほかの教材では、コンソールで作ったものと見比べやすいように、わざと名前を固定しています。

## 7. トークン：まだ決まっていない値

バケットの名前は、デプロイするまで決まりません。では、コードの中の `covers.bucketName` には、何が入っているのでしょうか。`CfnOutput` の下に、1 行足して確かめます。

```typescript
    console.log('bucketName =', covers.bucketName);
```

```bash
npx cdk synth -q
```

（`-q` は、テンプレートを画面に出さない、という意味です。）

```text
bucketName = ${Token[TOKEN.22]}
```

（`22` の部分は通し番号です。違う数字でもかまいません。）

本物の名前ではなく、`${Token[…]}` という **引換券** が入っています。これを **トークン** と呼びます。テンプレートでは、トークンの場所が `Ref: Covers71886580`（「このバケットの名前をここに入れて」という参照）に置き換わります。

```yaml
Outputs:
  CoversBucketName:
    Value:
      Ref: Covers71886580
```

> [!CAUTION]
> コードが動く時点では、本物の値はわかりません。ですから、`if (covers.bucketName.startsWith('mikazuki'))` のように、**トークンの中身で分かれ道を作る** ことはできません（引換券の文字を調べることになり、いつも思った結果になりません）。トークンは、ほかの部品にそのまま渡すために使います。

確かめたら、`console.log(…)` の行は消してください。

## 8. diff：変える前に、違いを見る

暗号化されていない通信（HTTP）を断る設定を足します。`blockPublicAccess` の下に、1 行足してください。

```typescript
      enforceSSL: true,
```

すぐにデプロイせず、まず **差分** を見ます。

```bash
npx cdk diff
```

```text
Stack MikazukiBooks
Hold on while we create a read-only change set to get a diff with accurate replacement information …
IAM Statement Changes
┌───┬─────────────────┬────────┬────────┬───────────┬──────────────────────────────────┐
│   │ Resource        │ Effect │ Action │ Principal │ Condition                        │
├───┼─────────────────┼────────┼────────┼───────────┼──────────────────────────────────┤
│ + │ ${Covers.Arn}   │ Deny   │ s3:*   │ AWS:*     │ "Bool": {                        │
│   │ ${Covers.Arn}/* │        │        │           │   "aws:SecureTransport": "false" │
│   │                 │        │        │           │ }                                │
└───┴─────────────────┴────────┴────────┴───────────┴──────────────────────────────────┘

Resources
[+] AWS::S3::BucketPolicy MikazukiBooks/Covers/Policy CoversPolicy191DF653

✨  Number of stacks with differences: 1
```

（見やすいように、右端の列を省いています。）

### diff の読み方

| 印 | 意味 | 注意 |
|---|---|---|
| `[+]` | 新しく **増える** | |
| `[-]` | **なくなる** | 後ろの `destroy` は本物も消える。`orphan` は本物は残る（RETAIN） |
| `[~]` | **変わる** | 後ろに `replace` や `(requires replacement)` があれば、**作り直し** |

いちばん上の **IAM Statement Changes** は、**権限の変化だけ** をまとめた表です。権限は事故につながりやすいので、別に見せてくれます。ここでは「HTTPS でない（`SecureTransport` が `false`）アクセスを、全部断る（`Deny`）」という決まりが、バケットポリシーに 1 つ増えます。

たった 1 行の `enforceSSL: true` が、**バケットポリシーというリソース 1 つ** になりました。これが L2 の便利さです。確かめたら、デプロイします。

```bash
npx cdk deploy
```

> [!IMPORTANT]
> `cdk diff` が比べるのは、「**いまのコード**」と「**最後にデプロイしたテンプレート**」です。だれかがコンソールで変えた設定は、diff には出ません（08 章）。

## 9. 1 行で、裏にいくつ増える？

もう 1 つ、設定を足します。S3 のバケットは、**中にファイルがあると消せません**。`removalPolicy: DESTROY` だけでは、後片付けで失敗します。`removalPolicy` の下に、次の行を足してください。

```typescript
      autoDeleteObjects: true,
```

```bash
npx cdk diff
```

`Resources` のところだけを抜き出すと、こうなります。

```text
Resources
[+] Custom::S3AutoDeleteObjects MikazukiBooks/Covers/AutoDeleteObjectsCustomResource …
[+] AWS::IAM::Role MikazukiBooks/Custom::S3AutoDeleteObjectsCustomResourceProvider/Role …
[+] AWS::Lambda::Function MikazukiBooks/Custom::S3AutoDeleteObjectsCustomResourceProvider/Handler …
[~] AWS::S3::Bucket MikazukiBooks/Covers Covers71886580
 └─ [~] Tags …
[~] AWS::S3::BucketPolicy MikazukiBooks/Covers/Policy CoversPolicy191DF653
 └─ [~] PolicyDocument …
```

1 行足しただけで、**Lambda 関数と IAM ロールが 1 つずつ** 増えました。スタックを消すときに、この Lambda が動いて、バケットの中身を先に消してくれるのです。`Custom::` で始まるものは **カスタムリソース** といい、CloudFormation に「この Lambda を呼んで」と頼む仕組みです。

> [!WARNING]
> `autoDeleteObjects: true` は、**データを全部消す仕掛けを、自分で取り付ける** ことです。練習・開発用だけにして、本番では付けません。

デプロイします。今度は、権限（IAM）が **広がる** 変更なので、確認が出ます。

```bash
npx cdk deploy
```

```text
This deployment will make potentially sensitive changes according to your current security approval level (--require-approval broadening).
Please confirm you intend to make the following modifications:
…
Do you wish to deploy these changes (y/n)?
```

表を読んで、「自分が足したものの分だけだ」と確かめてから、`y` を押します。

> [!TIP]
> この確認が出たら、毎回 `y` を押す前に、**`Effect` が `Allow` で、`Action` や `Resource` に `*` が多いもの** がないかを見る習慣を付けましょう。

## 10. 見本と見比べる

`work/lib/books-stack.ts` が、`steps/03-first-stack/lib/books-stack.ts` と同じになっているかを確かめます。

```typescript
import * as cdk from 'aws-cdk-lib';
import * as s3 from 'aws-cdk-lib/aws-s3';
import { Construct } from 'constructs';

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

    // ② デプロイの後に画面へ出す値
    new cdk.CfnOutput(this, 'CoversBucketName', { value: covers.bucketName });
  }
}
```

コマンドで比べることもできます（`work` で実行。違いがなければ、何も表示されません）。

```bash
git diff --no-index lib/books-stack.ts ../steps/03-first-stack/lib/books-stack.ts
```

### この章で使ったコマンド

| コマンド | すること | AWS が変わるか |
|---|---|---|
| `npx cdk synth` | テンプレートを作って表示する | 変わらない |
| `npx cdk bootstrap` | 準備用のスタックを作る（1 回だけ） | 変わる |
| `npx cdk diff` | 最後のデプロイとの違いを見る | 変わらない |
| `npx cdk deploy` | スタックを作る・変える | **変わる** |
| `npx cdk list` | スタックの名前の一覧を出す | 変わらない |

> [!NOTE]
> `cdk diff` は、正確な答えを出すために、CloudFormation の **変更セット**（変更の予定表）を一時的に作り、見た後で消します。本物のリソースは変わりません。`--method=template` を付けると、変更セットを作らずに、テンプレートだけを比べます。

---

## ✅ チェックリスト

- [ ] `cdk synth` のテンプレートで、`Covers71886580` と `DeletionPolicy` を見つけた
- [ ] L1 のバケットには `DeletionPolicy` がないことを見て、L1 の行を消した
- [ ] CloudFormation の画面で、`CDKToolkit` と `MikazukiBooks` の 2 つのスタックを見た
- [ ] `enforceSSL` と `autoDeleteObjects` を足す前に `cdk diff` を読み、増えるものを言えた
- [ ] `lib/books-stack.ts` が、`steps/03-first-stack/` と同じになった

## 💡 考えてみよう

- `removalPolicy: DESTROY` のままで `autoDeleteObjects` を付けずに、ファイルの入ったバケットのあるスタックを消すと、どうなるでしょうか。
- 友だちが「`console.log(covers.bucketName)` で、本物の名前が出ないのはバグだ」と言っています。どう説明しますか。

<details>
<summary>解答例</summary>

- CloudFormation がバケットを消そうとして、「空ではない」というエラーになり、スタックの削除が `DELETE_FAILED` で止まります。バケットを手で空にして、もう一度消します。
- バケットはまだ作られていないので、名前も決まっていません。CDK は、名前の代わりに **トークン（引換券）** を渡し、テンプレートでは `Ref` という参照に変えます。本物の名前は、デプロイの後に、出力やコンソールで見られます。

</details>

## 📝 SAA 試験のポイント

- CloudFormation の **DeletionPolicy**：`Retain`（残す）・`Delete`（消す）・`Snapshot`（写しを取って消す。RDS・EBS など）。**データを持つリソースを守る** 定番の答え。
- **変更セット**（Change Set）は、更新を実行する **前に**、何が変わるかを確かめる機能。
- **カスタムリソース** は、Lambda などを呼んで、CloudFormation にない処理を足す仕組み。
- S3 で **HTTPS だけを許す** には、バケットポリシーで `aws:SecureTransport` が `false` のアクセスを拒否する。
- 中身のある S3 バケットは、そのままでは削除できない。

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 API を育てる →](04-api.md)
