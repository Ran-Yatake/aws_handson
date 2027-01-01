# 09 CDK と見比べよう

[← 08 ドリフトとテスト](08-drift-test.md) ｜ [目次](../README.md) ｜ [次へ：10 後片付け →](10-cleanup.md)

## この章のゴール

- 同じ掲示板を作る **CDK のコード** を読み、Terraform のどこに当たるかを言える
- 作られるリソースの **数が違う理由** を説明できる
- 2 つの道具の違いを、**記録・失敗したとき・対応の広さ** で言える
- 自分なら、どちらを選ぶかを、理由つきで言える

---

## 1. 道すじの違い

![CDK と Terraform の道すじ](../images/cdk-vs-terraform.svg)

どちらも、最後にできる本物は同じです。違うのは、**だれが AWS の API を呼び、だれが記録を持つか** です。

- **CDK**：コード → テンプレート → **CloudFormation が** 作る。記録はスタック
- **Terraform**：コード → 予定 → **手元の Terraform が** 作る。記録は state

## 2. CDK 版を読む

CDK 版は `infra/` にあります。中心は `infra/lib/notice-board-stack.ts` の 1 つのファイルです。エディターで、`terraform/modules/notice_board/` と並べて開いてください。

### 権限の書き方

Terraform では、`lambda.tf` に IAM のポリシーを 1 行ずつ書きました。CDK では、2 行です。

```typescript
    // ⑤ aws_iam_role_policy に当たるところ。権限の中身は、CDK が組み立てる
    table.grants.readData(api);
    flyers.grants.read(api);
```

短くて、まちがいにくい書き方です。ただし、**実際に何が許可されたか** は、`cdk synth` の結果を見ないとわかりません。`readData` には、この掲示板では使わない読み取りの操作（`Query` など）も入ります。

### ルートの書き方

```typescript
    const integration = new HttpLambdaIntegration('Lambda', api);
    for (const routePath of ['/', '/notices', '/notices/{noticeId}']) {
      httpApi.addRoutes({ path: routePath, methods: [apigwv2.HttpMethod.GET], integration });
    }
```

Terraform の `for_each` に当たるのが、TypeScript の **ふつうの `for` 文** です。CDK は、プログラミング言語の機能を全部使えます。Terraform の HCL は、**わざと小さく** 作られています。

### 対応表

| すること | Terraform | CDK |
|---|---|---|
| つなぎ先・共通のタグ | `provider "aws"`・`default_tags` | `bin/app.ts` の `env`・`Tags.of(stack)` |
| 外から渡す値 | `variable` | `props`（`interface`） |
| 名前の組み立て | `locals` | `const name = …` |
| 部品にまとめる | `module` | `Construct`・`Stack` |
| 最後に見せる値 | `output` | `CfnOutput` |
| バケット | `aws_s3_bucket` ＋ `aws_s3_bucket_public_access_block` | `s3.Bucket`（1 つ） |
| 中身ごと消せるバケット | `force_destroy = true` | `autoDeleteObjects: true` |
| 画像を置く | `aws_s3_object` × 3 | `BucketDeployment` |
| 表 | `aws_dynamodb_table` | `dynamodb.TableV2` |
| Lambda のコード | `archive_file` ＋ `source_code_hash` | `Code.fromAsset`（zip と印は自動） |
| 権限 | `aws_iam_role` ＋ `aws_iam_role_policy` | `grants.readData`・`grants.read` |
| API から呼ぶ許可 | `aws_lambda_permission` | 自動で付く |
| 本物を残す | `lifecycle { destroy = false }`・`removed` | `RemovalPolicy.RETAIN` |
| 名前の変更 | `moved` | `cdk refactor`（執筆時点ではプレビュー）など |
| 手作業のものを取りこむ | `import` | `cdk import` |
| テスト | `terraform test` | `assertions` ＋ Jest |

## 3. 手元でテンプレートを作る

AWS にはつながずに、CDK が作るテンプレートを見られます。**Node.js 22 以上** が必要です（`node --version` で確かめます）。`work/` から移動します。

```bash
cd ../infra
npm install
npx cdk synth -q
```

`infra/cdk.out/HinataCdk.template.json` ができます。中を数えると、**リソースは 25 個** です。Terraform は 17 個でした。同じ掲示板なのに、なぜ違うのでしょうか。

| CDK で増えるもの | なぜ |
|---|---|
| Lambda が 2 つ多い（全部で 3 つ）と、そのロール・レイヤーなど | 「画像をバケットに置く」「バケットを空にする」ための、**裏方の Lambda**。CloudFormation には、ファイルを置く機能がないため |
| `Custom::…` が 2 つ | その裏方を呼ぶための部品（カスタムリソース） |
| バケットポリシー | 裏方が、バケットを空にできるようにするため |
| 呼び出しの許可が 3 つ | ルートごとに 1 つずつ付くため |

反対に、Terraform では画像 1 枚ずつがリソース（3 個）でしたが、CDK では 1 つにまとまっています。

> [!NOTE]
> **どちらが良い・悪いではありません**。CDK は、よくある手間を部品の中に隠してくれます。Terraform は、書いたものがそのまま本物になり、隠れたものが少なくなります。`cdk synth` の最後に出る `feature flags are not configured` は、お知らせです。教材には影響しません。

## 4. CDK 版をデプロイしてみる（やらなくてもよい）

時間がある人は、本物も見比べてみましょう。名前を `hinata-cdk-…` にしてあるので、Terraform 版とはぶつかりません。

CDK をはじめて使うアカウントでは、先に 1 回だけ準備（bootstrap）をします。

```bash
npx cdk bootstrap
npx cdk diff
npx cdk deploy
```

`ApiUrl` が出たら、お知らせを入れて開きます。

```bash
python ../tools/notices.py put --env cdk
```

見比べてほしいのは、次の点です。

- `cdk deploy` の表示と、`terraform apply` の表示
- コンソールの **CloudFormation** に、`HinataCdk` というスタックがあること。Terraform 版は、**ここには出ない**
- コンソールの **Lambda** に、自分では書いていない関数（`HinataCdk-Custom…`）があること

見終わったら、その場で消してかまいません（10 章でも案内します）。

```bash
npx cdk destroy
cd ../work
```

## 5. 比較表

| 見るところ | Terraform | AWS CDK（CloudFormation） |
|---|---|---|
| 書く言葉 | HCL（設定のための小さな言葉） | TypeScript・Python など |
| 扱えるもの | **AWS 以外も**（ほかのクラウド・SaaS） | AWS が中心 |
| 記録の置き場所 | **自分で用意し、自分で守る**（state） | AWS が持つ（スタック） |
| ロック | S3 の `use_lockfile` など、自分で設定する | CloudFormation が自動で行う |
| 予定を見る | `plan`（本物も読む） | `cdk diff`（既定では、前のテンプレートとの差） |
| ドリフト | ふだんの `plan` でわかる | `cdk drift` などで、別に調べる |
| 失敗したとき | できたところまで残る。続きから | 自動で巻き戻る |
| 作り直しの順番 | 既定は、消してから作る | 作ってから消す |
| 権限 | 実行する人（またはロール）が、**全部の権限** を持つ | 人は CloudFormation に頼むだけ。作る権限は、別のロールに渡せる |
| 便利な部品 | モジュール（Registry） | L2・L3 の Construct。`grants` など |
| 料金 | CLI は無料。チーム用の有料サービス（HCP Terraform）もある | 無料（AWS のリソースは、CloudFormation の追加料金なし） |
| ライセンス | BUSL 1.1（OpenTofu は MPL 2.0） | Apache 2.0 |

> [!NOTE]
> 以前は、CDK の書き方で Terraform を動かす **CDK for Terraform（CDKTF）** という道具もありました。**2025 年 12 月 10 日に非推奨** となり、HashiCorp によるサポートは終わっています。古い記事を見て、新しく始めないようにしてください。

## 6. どちらを選ぶか

| こんなとき | 向いているもの | 理由 |
|---|---|---|
| AWS だけを使い、開発者が TypeScript や Python に慣れている | **CDK** | 同じ言葉・同じテストの道具を使える |
| AWS と、ほかのクラウドや SaaS を一緒に管理する | **Terraform** | 1 つの書き方で足りる |
| 会社に、すでに Terraform の部品と、慣れた人がそろっている | **Terraform** | **人とチームの経験** が、いちばん効く |
| state の管理をしたくない、小さなチーム | **CDK** | 記録もロックも、AWS がしてくれる |
| サーバーレスで、Lambda のコードを何度も直す | **CDK**（または SAM） | アセットや watch が便利 |

> [!IMPORTANT]
> 「どちらが優れているか」ではなく、「**このチームが、2 年後も直せるのはどちらか**」で選びます。

### 混ぜて使うとき

2 つの道具を両方使う会社もあります。守ることは 1 つです。**1 つのリソースを、2 つの道具で管理しない**。たとえば、ネットワークは Terraform、アプリは CDK、と **持ち主を分けます**。値の受けわたしには、SSM パラメータストアを使うと、おたがいの記録を読まずに済みます。

## 7. 演習：CDK を Terraform に直す

次の CDK のコードを、Terraform で書くとどうなるでしょうか。まず、自分で書いてみてください。

```typescript
const queue = new sqs.Queue(this, 'RequestQueue', {
  queueName: `${name}-requests`,
  visibilityTimeout: cdk.Duration.seconds(60),
  retentionPeriod: cdk.Duration.days(4),
});
queue.grantSendMessages(api);
```

<details>
<summary>解答例</summary>

```hcl
resource "aws_sqs_queue" "requests" {
  name                       = "${local.name}-requests"
  visibility_timeout_seconds = 60
  message_retention_seconds  = 4 * 24 * 60 * 60
}

resource "aws_iam_role_policy" "send_requests" {
  name = "send-requests"
  role = aws_iam_role.api.name

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["sqs:SendMessage", "sqs:GetQueueAttributes", "sqs:GetQueueUrl"]
      Resource = aws_sqs_queue.requests.arn
    }]
  })
}
```

- CDK の `Duration` は単位つき、Terraform は **秒の数字** です。引数の名前に `_seconds` と書いてあるので、まちがえずに済みます。
- `grantSendMessages` の 1 行が、ポリシー 1 つ分になりました。

</details>

---

## ✅ チェックリスト

- [ ] `infra/` のコードと、`terraform/modules/notice_board/` を並べて読んだ
- [ ] `cdk synth` で、テンプレートを作った
- [ ] CDK のほうがリソースの数が多い理由を言える
- [ ] 自分なら、どちらを選ぶかを、理由つきで言える
- [ ] CDK 版をデプロイした人は、`cdk destroy` をした（または 10 章で消す）

## 💡 考えてみよう

- Terraform で作ったバケットを、CDK のスタックに `cdk import` で取りこみました。Terraform の state からも外さないと、何が起きるでしょうか。
- 「CDK なら state の心配がない」と言えるのは、なぜでしょうか。その代わりに、何をあきらめていますか。

<details>
<summary>解答例</summary>

- 2 つの道具が、同じバケットを管理します。片方が直した設定を、もう片方が元に戻し合い、片方の `destroy` で、もう片方が使っているバケットが消えます。05 章の `removed`（`destroy = false`）で、先に Terraform から手放します。
- CloudFormation が、記録とロックを AWS の中で持つからです。その代わり、**AWS 以外のもの** は扱いにくく、CloudFormation が対応していない新しい機能は、すぐには使えないことがあります。

</details>

## 📝 SAA 試験のポイント

- AWS のサービスとして IaC を問われたら、**CloudFormation**（コードで書くなら **CDK**、サーバーレスなら **SAM**）。
- CloudFormation に **サービスロール** を渡すと、利用者に広い権限を持たせずに、スタックを作らせることができる。
- CloudFormation にない処理は、**カスタムリソース**（裏で Lambda を呼ぶ）で補う。
- CloudFormation の AWS のリソースには、**追加料金がかからない**。作ったリソースの料金だけを払う。

[← 08 ドリフトとテスト](08-drift-test.md) ｜ [目次](../README.md) ｜ [次へ：10 後片付け →](10-cleanup.md)
