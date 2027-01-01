# 11 発展課題とトラブルシューティング

[← 10 後片付け](10-cleanup.md) ｜ [目次](../README.md) ｜ [次へ：確認テスト →](quiz.md)

## この章のゴール

- 困ったときに、エラーの文から原因を探せる
- 次に学ぶことを、自分で選べる

---

## 1. トラブルシューティング

エラーが出たら、まず「**どの段階で失敗したか**」を見ます。

| 段階 | 見分け方 | 見る場所 |
|---|---|---|
| **コードを動かすとき**（synth） | すぐに失敗する。`TSError` や `Error:` が出る | ターミナルに出た、ファイル名と行の番号 |
| **AWS につなぐとき** | 認証・bootstrap のことばが出る | 認証情報・リージョン |
| **CloudFormation が作るとき** | 進み具合の表示の途中で失敗する | CloudFormation の **イベント** |
| **動かすとき** | デプロイは成功。でもページがエラー | Lambda の **ログ** |

### コードを動かすとき

| エラー・症状 | 原因 | 直し方 |
|---|---|---|
| `error TS2820: Type '"DESTROY"' is not assignable to type 'RemovalPolicy \| undefined'. Did you mean 'RemovalPolicy.DESTROY'?` | 型のまちがい。文字ではなく、決まった値を渡す | 出ている案内のとおり、`cdk.RemovalPolicy.DESTROY` にする |
| `Cannot find module '../lib/…'` | ファイルの名前か場所が違う | ファイルを作ったか、つづりが同じかを見る |
| `There is already a Construct with name 'Books' in …` | 同じ場所に、同じ ID の部品が 2 つある | 片方の ID を変える（**データを持たないほう** を変える） |
| `section 'Resources' already contains '…'` | 論理 ID がぶつかった。`'Default'` という ID は、論理 ID の計算で無視されるので、起きやすい | ID を `'Stage'` などに変える |
| `Cannot find asset at …` | `path.join(__dirname, …)` の場所が違う | `'..'` の数を確かめる |
| `--app is required …` | `cdk.json` のないフォルダで実行した | `cd work` などで移動する |
| `Template validation found issues` という注意 | スタックの中身が空、など | 書いたコードを保存したかを確かめる |

### AWS につなぐとき

| エラー・症状 | 原因 | 直し方 |
|---|---|---|
| `Unable to resolve AWS account to use`・認証情報が見つからない | サインインの期限切れ、プロファイルの指定忘れ | `aws sts get-caller-identity` で確かめ、`aws sso login` や `aws login` をもう一度。`AWS_PROFILE` も見る |
| `SSM parameter /cdk-bootstrap/hnb659fds/version not found. Has the environment been bootstrapped?` | そのアカウント・リージョンの bootstrap がまだ | `npx cdk bootstrap` |
| Python のスクリプトだけが `MissingDependencyException`（`botocore[crt]` が必要）で止まる | `aws login` の認証情報を読む部品が入っていない | 仮想環境を有効にして、`pip install -r tools/requirements.txt` をもう一度 |
| 古い bootstrap だという案内 | `CDKToolkit` が古い | もう一度 `npx cdk bootstrap` |

### CloudFormation が作るとき

| エラー・症状 | 原因 | 直し方 |
|---|---|---|
| `… already exists` | 同じ物理名のものが、もうある | 名前を固定していないか。前の実習の残りがないかを見る |
| `Export … cannot be deleted as it is in use by …` | 強い参照を、1 回で外そうとした | 07 章の「2 回に分ける」 |
| `DELETE_FAILED`（バケットが空ではない） | 中身のあるバケットは消せない | バケットを空にして、もう一度消す |
| 終了保護のために消せない | 守りが付いている（正常） | 10 章の 3 節 |
| `UPDATE_ROLLBACK_FAILED` | 巻き戻しにも失敗 | 原因を直し、`npx cdk rollback <スタック名>` |

### 動かすとき

| 症状 | 原因 | 直し方 |
|---|---|---|
| ページに「まだ本がありません」 | 表が空 | `tools/books.py put`。スタックの名前（`MikazukiDev-Data` など）を確かめる |
| `Internal Server Error` | Lambda の中でエラー | Lambda → **モニタリング** → CloudWatch のログを見る。`AccessDeniedException` なら `grants` を忘れていないか |
| 表紙だけ見えない | 署名付き URL の期限（5 分）切れ、または画像が入っていない | ページを読み込み直す。バケットの中を見る |
| 変えたのに、変わらない | デプロイを忘れた、別の環境のページを見ている | `npx cdk diff` と、ページの「環境」の表示を見る |

> [!TIP]
> `npx cdk deploy --verbose` を付けると、細かい記録が出ます。量が多いので、ふつうの表示で足りないときだけ使います。

## 2. 発展課題

### 課題 1：アラームを足す（やさしい）

Lambda のエラーが 1 回でも出たら気づけるように、`BookApi` に CloudWatch のアラームを足しましょう。`this.handler.metricErrors()` から作れます。開発用では作らず、本番用だけで作るには、どこに設定を足せばよいでしょうか。

<details>
<summary>ヒント</summary>

`EnvConfig` に `enableAlarm: boolean` を、`BookApiProps` に `enableAlarm?: boolean` を足します。`BookApi` の中で、次のように書きます。

```typescript
if (props.enableAlarm) {
  this.handler.metricErrors({ period: cdk.Duration.minutes(5) }).createAlarm(this, 'ErrorAlarm', {
    threshold: 1,
    evaluationPeriods: 1,
  });
}
```

「本番用にはアラームが 1 つあり、開発用にはない」というテストも書きましょう。`template.resourceCountIs('AWS::CloudWatch::Alarm', 1)` が使えます。標準のアラームは、数が少なければ無料枠に入りますが、試したら消してください。

</details>

### 課題 2：強い参照から、弱い参照へ（ふつう）

`cdk.json` の `"strong"` を `"both"` に変えて、`npx cdk diff "MikazukiDev/*"` を見ます。次に `"weak"` に変えて、もう一度見ます。**2 段階に分ける** と、どちらのデプロイも Export の取り合いにならないことを、diff から説明してみましょう。開発用で、実際にデプロイしてもかまいません。

<details>
<summary>ヒント</summary>

`both` では、データのスタックに **Export が残ったまま**、新しい出力が増えます。API のスタックは `Fn::GetStackOutput` に切り替わります。これで、Export を使う人がいなくなります。次に `weak` にすると、もう使われていない Export だけが消えます。いきなり `weak` にすると、古い API のスタックがまだ使っている Export を消そうとして、失敗します。

</details>

### 課題 3：決まりを自動で調べる（ふつう）

**cdk-nag** は、「バケットの設定は安全か」「権限に `*` がないか」などを、synth のときに自動で調べる道具です。`infra/` を写したもので試し、出てきた指摘を 1 つずつ読んで、「直す」か「理由を書いて見送る」かを決めてみましょう。タグと同じで、**Stage の中にも届いているか** を確かめるのがポイントです。

### 課題 4：新しいプロジェクトを、自分で始める（ふつう）

空のフォルダで、次を実行します。

```bash
npx cdk init app --language typescript
```

できたファイルを、この教材の `work/` と見比べましょう。`cdk.json` に並ぶ設定、テストの設定、コードを動かす道具（`tsx`）などの違いを探します。

## 3. 次に進む教材

| 学びたいこと | 教材 |
|---|---|
| テストとデプロイを自動にする | [GitHub Actions で自動デプロイしよう](../../github-actions-cicd/README.md) |
| ほかの題材の CDK を読む | [SQS と SNS でシステムを疎結合にしよう](../../sqs-sns-decoupling/README.md)・[DynamoDB の教材](../../dynamodb-basics/README.md) |
| 権限をもっと深く | [IAM で安全な権限設計を学ぼう](../../iam-basics/README.md) |
| 監視とアラーム | [CloudWatch の教材](../../cloudwatch-monitoring/README.md) |
| 秘密の値の扱い方 | [KMS と Secrets Manager の教材](../../kms-secrets-basics/README.md) |

### 公式の資料

- [AWS CDK デベロッパーガイド](https://docs.aws.amazon.com/ja_jp/cdk/v2/guide/home.html)
- [CDK のベストプラクティス（英語）](https://docs.aws.amazon.com/cdk/v2/guide/best-practices.html)
- [CDK の API リファレンス（英語）](https://docs.aws.amazon.com/cdk/api/v2/)
- [CloudFormation のテンプレートリファレンス（英語）](https://docs.aws.amazon.com/AWSCloudFormation/latest/TemplateReference/)：プロパティごとの **Update requires** が調べられます

> [!NOTE]
> CDK は、ほぼ毎週新しい版が出ます。この教材の `package-lock.json` は、確かめた版に固定してあります。版を上げるときは、`npm update` の後に `npx jest` と `npx cdk diff` を実行し、**思わぬ変更が出ないか** を見てからデプロイします。

---

## ✅ チェックリスト

- [ ] エラーの 4 つの段階（コード・接続・CloudFormation・実行）を区別できる
- [ ] 発展課題から、1 つ選んで試した（作ったものは消した）

## 💡 考えてみよう

- `npx cdk deploy` が失敗しました。エラーの文は長い英語です。最初に、どこを見ますか。

<details>
<summary>解答例</summary>

- 段階を見分けます。進み具合の表示が出る前なら、ターミナルに出た **ファイル名と行番号**（自分が書いたファイルのもの）を見ます。表示の途中で止まったなら、CloudFormation の **イベント** で、いちばん早い `FAILED` の理由を読みます。

</details>

## 📝 SAA 試験のポイント

- 複数のアカウント・リージョンに同じ構成を配るなら **CloudFormation StackSets**。
- 社内の利用者に、決まった構成だけを作らせるなら **AWS Service Catalog**。
- 構成が決まりに合っているかを、続けて調べるなら **AWS Config**。

[← 10 後片付け](10-cleanup.md) ｜ [目次](../README.md) ｜ [次へ：確認テスト →](quiz.md)
