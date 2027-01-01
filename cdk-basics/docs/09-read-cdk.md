# 09 ほかの教材の CDK を読もう

[← 08 運用](08-operations.md) ｜ [目次](../README.md) ｜ [次へ：10 後片付け →](10-cleanup.md)

## この章のゴール

- はじめて見る CDK のプロジェクトを、**決まった順番** で読める
- 「[サーバーレス API の入門教材](../../serverless-api-basics/README.md)」の CDK を読み、質問に答えられた
- この教材の書き方との違いを、良し悪しの理由と一緒に説明できる
- **ベストプラクティス** のチェック表で、コードを見直せる

---

> [!NOTE]
> この章では、**AWS に何も作りません**。0 円です。ほかの教材のファイルは、**読むだけ** にして、書き換えないでください。

## 1. 読む順番

はじめて見るコードを、上から 1 行ずつ読むと疲れてしまいます。外側から内側へ、次の順に読みます。

| 順番 | 見るもの | わかること |
|---|---|---|
| 1 | `cdk.json` | どのファイルから動くか。変えられる設定（`context`） |
| 2 | `bin/app.ts` | スタックはいくつか。デプロイ先。何を渡しているか |
| 3 | `lib/` の `interface …Props` | このスタックに渡せる設定 |
| 4 | `lib/` の **`new` だけ** を拾い読み | どんなリソースがあるか |
| 5 | `grant`・`addToPolicy`・`environment` | 部品どうしの **つながり** と権限 |
| 6 | `removalPolicy`・`…Name:` | 消えるとどうなるか。名前が固定されているか |
| 7 | `npx cdk synth` | 本当にできるもの。答え合わせ |

> [!TIP]
> 4 の「`new` だけを拾う」には、エディターの検索で `new ` と打つのが簡単です。リソースの一覧が、30 秒で手に入ります。

## 2. 演習：お知らせ掲示板の API を読む

題材は、`serverless-api-basics/infra/` です。架空の「そらいろクラブ」の、お知らせ掲示板の API です。エディターで、次の 3 つを開いてください。

- `serverless-api-basics/infra/cdk.json`
- `serverless-api-basics/infra/bin/app.ts`
- `serverless-api-basics/infra/lib/serverless-api-basics-stack.ts`

解説が必要なときは、その教材の 07 章（[答え合わせ：同じ構成をコードで作る](../../serverless-api-basics/docs/07-cdk.md)）を見ます。まずは、**自分の力で** 次の質問に答えてみましょう。

### 質問 1：スタックはいくつで、設定はどこから来ますか

<details>
<summary>答え</summary>

スタックは `ServerlessApiBasicsStack` の **1 つ** です。設定（クラブの名前・メモリ・スロットリングなど）は、`cdk.json` の `context` に書いてあり、`bin/app.ts` が `app.node.tryGetContext(…)` で読んで、**props** としてスタックに渡しています。

`npx cdk deploy -c lambdaMemoryMb=512` のように、コマンドで上書きもできます。この教材の `env-config.ts` と、役割は同じです。

</details>

### 質問 2：`new` を拾うと、どんなリソースがありますか

<details>
<summary>答え</summary>

- `dynamodb.TableV2`（お知らせの表）
- `logs.LogGroup`（ログの置き場所）
- `iam.Role`（Lambda の実行ロール）と `iam.PolicyStatement`（権限の 1 項目）
- `lambda.Function`（API の本体）
- `apigwv2.HttpApi` と `apigwv2.HttpStage`（入り口と、公開する場所）
- `HttpLambdaIntegration`（API と Lambda のつなぎ）
- `CfnOutput` が 5 つ

04 章で作ったものと、ほとんど同じ顔ぶれです。S3 のバケットだけがありません。

</details>

### 質問 3：Lambda は、表に何ができますか。この教材と、書き方はどう違いますか

<details>
<summary>答え</summary>

`Scan`・`GetItem`・`PutItem`・`DeleteItem` の **4 つの操作だけ** です。お知らせを投稿・削除するので、書き込みもできます。

この教材では `table.grants.readData(fn)` と書きました。あちらでは、`iam.Role` を自分で作り、`role.addToPolicy(…)` に **操作の名前を並べて** います。「まとめて読み書き」の権限（`readWriteData`）には、使わない操作も入るので、4 つだけに絞るためです。

いまの書き方なら、次の 1 行でも、同じ 4 つの操作だけを許可できます。

```typescript
table.grants.actions(role, 'dynamodb:Scan', 'dynamodb:GetItem', 'dynamodb:PutItem', 'dynamodb:DeleteItem');
```

</details>

### 質問 4：`tableName` を変えてデプロイすると、どうなりますか

<details>
<summary>答え</summary>

**表が作り直しになり、中のお知らせが全部消えます**。diff を取ると、こうなります。

```text
[~] AWS::DynamoDB::GlobalTable ServerlessApiBasicsStack/NoticesTable NoticesTable095FDDAC replace
 └─ [~] TableName (requires replacement)
     ├─ [-] serverless-api-basics-notices
     └─ [+] serverless-api-basics-notices-v2
```

表の名前は、後から変えられないプロパティだからです（05 章の実験 E）。`removalPolicy` が `DESTROY` なので、古い表は残りません。

</details>

### 質問 5：ロググループを、なぜ自分で作っているのでしょうか

<details>
<summary>答え</summary>

作らないと、Lambda がはじめて動いたときに、**保存期間が無期限** のロググループを自動で作るからです。そのロググループは CloudFormation の管理の外にあるので、`cdk destroy` でも **消えません**。自分で作れば、1 週間で消す設定にでき、スタックと一緒に片付きます。

</details>

### 質問 6：このスタックを、開発用と本番用の 2 つにするには、何を直しますか

<details>
<summary>答え</summary>

このままでは、同じアカウントに 2 つは作れません。`tableName`・`functionName`・`roleName`・`logGroupName` が **固定** なので、2 つ目で「同じ名前のものが、もうある」と失敗します。次のように直します。

1. 名前を決めている行を消す（または、環境の名前を入れる）
2. `removalPolicy` を、props で変えられるようにする
3. Stage で包み、環境ごとの設定を渡す

あちらの教材で名前を固定しているのは、コンソールで作ったものと **見比べやすくする** ためです。**目的が違えば、良い書き方も変わります**。

</details>

### もう一歩：synth で答え合わせ（任意）

自分の予想を、テンプレートで確かめたい人は、次を実行します。この教材とは別に、道具を入れる必要があります。

```bash
cd ../../serverless-api-basics/infra
npm install
npx cdk synth
```

`Resources` の数を、数えてみてください。`new` で書いた数より多い **15 個** です。統合・ルート・呼び出しの許可などを、L2 が足しているからです。

> [!NOTE]
> 画面に、`Role#addToPolicy is deprecated` という注意が出ることがあります。**deprecated**（非推奨）は、「まだ動くが、将来なくなるので、新しい書き方に変えてください」という意味です。CDK を新しくすると、こういう注意がときどき増えます。すぐに壊れるわけではないので、落ち着いて、書いてある新しい名前に置き換えます。

確かめたら、`cd ../../cdk-basics/work` で戻ります。

## 3. よく見る書き方の対応表

この教材集のほかの教材で、よく出てくる書き方です。

| 見かけたら | 意味 | この教材での説明 |
|---|---|---|
| `import { Stack, CfnOutput } from 'aws-cdk-lib'` | `cdk.Stack` の `cdk.` を省く書き方。同じもの | 02 章 |
| `table.grantReadData(fn)` | `table.grants.readData(fn)` の古い書き方 | 04 章 |
| `app.node.tryGetContext('region')` | `cdk.json` の `context` の値を読む | 07 章 |
| `new xxx.CfnYyy(…)` | L1。CloudFormation と 1 対 1 | 03 章 |
| `xxx.node.defaultChild as CfnYyy` | L2 の中の L1 を取り出す | 05 章 |
| `node.addDependency(…)` | 作る順番を、自分で決める | 08 章 |
| `Xxx.fromYyyName(this, 'Id', '名前')` | **すでにあるもの** を、名前や ARN で参照する。新しくは作らない | 下の注意 |
| `Duration.seconds(10)` | 時間の長さ。単位のまちがいを防ぐ | 04 章 |

> [!NOTE]
> `fromYyy` で参照したものは、CDK の管理の外です。権限を付ける `grants` が、ポリシーの一部にしか効かないことがあります。`ec2.Vpc.fromLookup(…)` のように **Lookup** が付くものは、synth のときに AWS へ問い合わせ、結果を `cdk.context.json` に保存します。このファイルは、毎回同じ結果にするために、**Git に入れます**（この教材は Lookup を使わないので、`.gitignore` で外しています。自分のプロジェクトで使うときは、外さないでください）。

## 4. ベストプラクティスのチェック表

公式の [CDK のベストプラクティス](https://docs.aws.amazon.com/cdk/v2/guide/best-practices.html) をもとに、この教材で学んだことをまとめました。自分のコードや、ほかの人のコードを見るときに使ってください。

| | 確かめること | 理由 | 章 |
|---|---|---|---|
| 1 | データを持つものの **construct ID を変えていない** か | 作り直しで、データが消える | 05 |
| 2 | 論理 ID を見張る **テスト** があるか | 人の目だけでは見落とす | 06 |
| 3 | 本番のデータに **RETAIN と削除保護** があるか | 最後の守り | 05・07 |
| 4 | **物理名を固定していない** か（固定するなら、理由があるか） | 作り直しや、2 つ目の環境で失敗する | 03・09 |
| 5 | 権限は **grants** で、必要な分だけか | `*` を自分で書くと、広がりすぎる | 04 |
| 6 | 環境の違いは **設定（props）** に出ているか | `if` が散らばると読めない | 07 |
| 7 | コードの中で、環境変数や時刻を **あちこちで** 読んでいないか | 同じコードから、いつも同じテンプレートができるようにする | 07 |
| 8 | ログの **保存期間** を決めているか | 決めないと、ずっと残って料金がかかる | 04 |
| 9 | 秘密の値を、コードや `cdk.json` に **書いていない** か | テンプレートや Git に、そのまま残る。Secrets Manager などを使う | ― |
| 10 | デプロイの前に **diff を読んだ** か | 機械は、消してよいかどうかを判断できない | 05 |

> [!CAUTION]
> 9 に注意してください。Lambda の環境変数に秘密の値を直接書くと、**テンプレートにそのまま** 入ります。秘密の扱い方は、「[KMS と Secrets Manager の教材](../../kms-secrets-basics/README.md)」で学べます。

---

## ✅ チェックリスト

- [ ] 7 つの順番で、`serverless-api-basics` の CDK を読んだ
- [ ] 質問 1〜6 に、自分のことばで答えた
- [ ] 名前を固定することの、良い点と困る点を言える
- [ ] チェック表を、自分の `work/` のコードに当てはめてみた

## 💡 考えてみよう

- この教材集から、興味のある教材をもう 1 つ選び、`lib/` の `new` だけを拾ってみましょう。リソースは何種類ありますか。知らないものはありますか。
- チェック表で見たとき、この教材の `infra/` にも、本番で使うなら直したい点があります。1 つ見つけてください。

<details>
<summary>解答例</summary>

- 教材によって違います。知らない部品があったら、VS Code でマウスを乗せて説明を読むか、`aws-cdk-lib` の公式リファレンスで調べます。
- たとえば、**API に認証がない**、**エラーや遅さに気づくアラームがない**、**開発用と本番用が同じ AWS アカウントにある**、などです。アラームは「[CloudWatch の教材](../../cloudwatch-monitoring/README.md)」で扱います。

</details>

## 📝 SAA 試験のポイント

- **秘密の値** は、テンプレートやコードに書かず、**Secrets Manager** や **パラメータストア（SecureString）** から読む。
- Lambda のログは **CloudWatch Logs** に入る。**保存期間** は既定で無期限なので、自分で決める。
- IAM のポリシーは、**操作（Action）と相手（Resource）の両方** を絞る。
- 物理名を固定しないほうが、置き換えや複数の環境に強い。

[← 08 運用](08-operations.md) ｜ [目次](../README.md) ｜ [次へ：10 後片付け →](10-cleanup.md)
