# 11 発展課題とトラブルシューティング

[← 10 後片付け](10-cleanup.md) ｜ [目次](../README.md) ｜ [次へ：確認テスト →](quiz.md)

## この章のゴール

- 困ったときに、エラーの文から原因を探せる
- 学んだことを使って、掲示板をもう一歩育てられる
- 次に学ぶことを選べる

---

## 1. トラブルシューティング

### 困ったときの、調べる順番

1. **エラーの 1 行目** と、`on 〇〇.tf line 〇`（場所）を読む
2. `terraform validate` で、書き方のまちがいを除く
3. `aws sts get-caller-identity` で、**だれとして・どのアカウントに** つないでいるかを見る
4. `terraform plan` で、いまの本物との差を見る
5. それでもわからなければ、環境変数 `TF_LOG=DEBUG` を付けて、くわしい記録を見る（**記録に値が出ることがある** ので、人に渡す前に中を確かめる。終わったら外す）

### init・つなぎ方

| 症状 | 原因 | 直し方 |
|---|---|---|
| `No valid credential sources found` | サインインの期限切れ、プロファイルの指定忘れ | `aws login` か `aws sso login`。`AWS_PROFILE` を確かめる |
| 同じエラーが **`init` のときだけ** 出る | Terraform が古く、S3 の state で `aws login` が使えない | 1.15 以上にする |
| `Unsupported Terraform Core version` | `required_version` より古い（OpenTofu で動かしたときも出る） | Terraform を新しくする |
| `Backend configuration changed` | `backend` の書き方や、渡す値を変えた | 引っ越すなら `-migrate-state`、つなぎ直すだけなら `-reconfigure` |
| `-backend-config` や `-target` がおかしなエラーになる | PowerShell が、引数を `.` で切った | 引数全体を `"` で囲む |
| `NoSuchBucket`・`S3 bucket "…" does not exist` | `state.s3.tfbackend` の名前のまちがい | `terraform/bootstrap` で `terraform output` を見て直す |
| `Inconsistent dependency lock file` | provider の条件を変えた | `terraform init`（上げたいときは `-upgrade`） |

### plan・apply

| 症状 | 原因 | 直し方 |
|---|---|---|
| `Error acquiring the state lock` | だれかが作業中。または、前の作業の鍵が残った | `Who` と `Created` を見る。だれもいなければ `force-unlock`（06 章） |
| `Saved plan is stale` | 予定を作った後に、state が変わった | `plan -out` からやり直す |
| `ResourceInUseException`・`EntityAlreadyExists`・`ParameterAlreadyExists` | 同じ名前のものが、**state の外** にもうある | 自分のものなら `import`。いらないものなら消す。ほかの人のものなら名前を変える |
| 何も変えていないのに `to add` がたくさん出る | 違うフォルダ・違うアカウント・違う state を見ている | フォルダ、`get-caller-identity`、`backend` の `key` を確かめる |
| 全部が `destroy` と `add` になる | アドレスが変わった（名前の変更・モジュール化） | `moved` を書く（05・07 章） |
| `Invalid for_each argument`（値が `apply` の後でないと決まらない） | `for_each` のキーに、まだ決まっていない値（ID など）を使った | キーは、**自分で決めた名前** にする |
| `Cycle: …` | 参照が、ぐるぐる回っている | 片方の参照を、別のリソースに分ける |
| `AccessDenied` | 権限が足りない | エラーに出た操作の名前（`iam:CreateRole` など）を確かめる |

### 掲示板が動かない

| 症状 | 原因 | 直し方 |
|---|---|---|
| `{"message":"Internal Server Error"}` | `aws_lambda_permission` がない、コードのエラー | `api.tf` の ⑤ を見比べる。**CloudWatch Logs** の `/aws/lambda/hinata-practice-api` を見る |
| どの道を開いても `その道はありません` と出る | `payload_format_version` を書き忘れて 1.0 になった。`event` に `routeKey` が入らない | `api.tf` の ② に `payload_format_version = "2.0"` があるかを見る |
| `{"message":"Not Found"}` | ルートにない道を開いた | `GET /`・`/notices`・`/notices/n001` を試す |
| 「まだお知らせがありません」 | データを入れていない。環境が違う | `notices.py put`（本番用は `--env prod`） |
| 画像だけが出ない | 実行ロールの `s3:GetObject` がない。署名付き URL の 5 分が過ぎた | ページを読みこみ直す。`lambda.tf` の ④ を見る |
| `app.py` を直したのに変わらない | `source_code_hash` がない、`apply` していない | `plan` に `~` が出るかを見る |

### destroy

| 症状 | 原因 | 直し方 |
|---|---|---|
| 表が消せない（削除保護） | `protect_data = true` のまま | 10 章の 3 節 |
| `BucketNotEmpty` | `force_destroy` が `false` のまま。`true` にして **`apply` していない** | 先に `apply`、次に `destroy` |
| state がなくて、消せない | バケットを先に消した | 10 章の 6 節の手順で、手で消す |

## 2. 発展課題

### 課題 1：HTTPS だけを許す（やさしい）

チラシのバケットに、「暗号化されていない通信（HTTP）を断る」バケットポリシーを付けてください。CDK の `enforceSSL: true` と同じものです。

<details>
<summary>ヒントと解答例</summary>

`aws_s3_bucket_policy` を使い、`Deny` で `aws:SecureTransport` が `false` のときを断ります。

```hcl
resource "aws_s3_bucket_policy" "flyers" {
  bucket = aws_s3_bucket.flyers.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid       = "DenyInsecureTransport"
      Effect    = "Deny"
      Principal = "*"
      Action    = "s3:*"
      Resource  = [aws_s3_bucket.flyers.arn, "${aws_s3_bucket.flyers.arn}/*"]
      Condition = {
        Bool = { "aws:SecureTransport" = "false" }
      }
    }]
  })

  depends_on = [aws_s3_bucket_public_access_block.flyers]
}
```

モジュールに足せば、練習用と本番用の **両方** に付きます。

</details>

### 課題 2：決まりをテストに足す（やさしい）

「本番用のログは、30 日以上残す」「Lambda のメモリは 128 MB 以上 1024 MB 以下」という決まりを、`terraform test` と `variable` の `validation` で見張ってください。

<details>
<summary>ヒントと解答例</summary>

```hcl
variable "memory_size" {
  description = "Lambda のメモリ（MB）"
  type        = number
  default     = 256

  validation {
    condition     = var.memory_size >= 128 && var.memory_size <= 1024
    error_message = "memory_size は 128〜1024 にしてください。"
  }
}
```

テストでは、`memory_size = 4096` を渡して `expect_failures = [var.memory_size]` と書きます。ログの日数は、`protect_data` が `true` のときだけの決まりなので、`var.protect_data ? var.log_retention_days >= 30 : true` のような条件にします。変数の `validation` から、**ほかの変数を見る** ことは、Terraform 1.9 からできます。

</details>

### 課題 3：アラームを付ける（ふつう）

Lambda のエラーが出たら気づけるように、`aws_cloudwatch_metric_alarm` と `aws_sns_topic` を足してください。通知先のメールアドレスは、`.tf` に直接書かず、変数で渡します。CloudWatch の考え方は「[CloudWatch の教材](../../cloudwatch-monitoring/README.md)」にあります。

### 課題 4：GitHub Actions から動かす（むずかしい）

自分の新しいリポジトリに `.tf` を入れ、プルリクエストで `fmt -check`・`validate`・`test`・`plan` が動くようにしてください。

- アクセスキーは置かず、**OIDC** を使います（「[GitHub Actions の教材](../../github-actions-cicd/README.md)」）。
- `plan` 用のロールは、**読み取り** と、state のロックに必要な権限だけにします。
- `.terraform.lock.hcl` を、忘れずに入れます。

### 課題 5：OpenTofu で動かす（ふつう）

[OpenTofu](https://opentofu.org/) を入れ、`work/` のコピーを `tofu init`・`tofu plan` で動かしてみてください。`required_version` は、OpenTofu の版の番号に合わせて直します。

> [!CAUTION]
> **同じ state を、Terraform と OpenTofu の両方で使わない** でください。片方で書いた state を、もう片方が読めなくなることがあります。試すときは、**別の `key`・別の `environment`** にします。

## 3. ベストプラクティスのまとめ

- [ ] `required_version` と、provider の版の上の限りを書いた
- [ ] `.terraform.lock.hcl` を共有し、state と予定のファイルは共有しない
- [ ] state は S3 に置き、**バージョニング** と **`use_lockfile`** を有効にした
- [ ] 環境ごとに、state の `key`（できればアカウントも）を分けた
- [ ] いくつも作るときは、`count` ではなく `for_each`
- [ ] 名前を変えたら `moved`。**`to destroy` が 0 でなければ、全部読む**
- [ ] データを持つものには、**AWS 側の** 削除保護とバックアップ
- [ ] 秘密の値は state に入れない（AWS に作らせる・`ephemeral`・write-only）
- [ ] アクセスキーを `.tf` に書かない。CI/CD は OIDC
- [ ] 決まりは、`validation` と `terraform test` に書く
- [ ] 1 つのリソースを、2 つの道具で管理しない

## 4. 次に学ぶこと

| 学びたいこと | 教材・資料 |
|---|---|
| CDK をもっとくわしく | [CDK 入門](../../cdk-basics/README.md) |
| 鍵を置かない自動デプロイ | [GitHub Actions で自動デプロイしよう](../../github-actions-cicd/README.md) |
| アカウントを分けて管理する | [複数アカウントを安全に管理しよう](../../multi-account-governance/README.md) |
| API に認証を付ける | [認証付きのチームボードを作ろう](../../serverless-auth-app/README.md) |
| 秘密の値と暗号化 | [KMS と Secrets Manager の教材](../../kms-secrets-basics/README.md) |
| 公式のドキュメント | [Terraform の言葉の説明](https://developer.hashicorp.com/terraform/language)・[AWS provider](https://registry.terraform.io/providers/hashicorp/aws/latest/docs) |

> [!TIP]
> provider のドキュメントは、左の検索欄に `aws_sqs_queue` のようにリソースの名前を入れて探します。見るのは **Example Usage**（例）・**Argument Reference**（書ける引数。`Forces new resource` に注意）・**Attribute Reference**（参照できる値）・**Import** の 4 か所です。

---

## ✅ チェックリスト

- [ ] エラーの 1 行目と、場所（ファイルと行）を読む習慣がついた
- [ ] 発展課題を 1 つやってみた（または、やり方を説明できる）
- [ ] 発展課題で作ったものも、全部消した

## 💡 考えてみよう

- この教材集のどれか 1 つの CDK の構成を、Terraform で書き直すとしたら、どこがいちばん大変そうでしょうか。

<details>
<summary>解答例</summary>

`grants` が書いてくれていた **IAM のポリシー** と、L2・L3 の部品が裏で作っていたもの（ロール・セキュリティグループ・呼び出しの許可など）を、自分で全部書くところです。まず `cdk synth` でテンプレートを作り、**何が作られているかを数える** と、書き忘れを防げます。

</details>

## 📝 SAA 試験のポイント

- 「**少ない手間で、同じ環境をくり返し作る**」なら CloudFormation などの IaC。
- 「**手作業の変更を見つける**」ならドリフト検出・AWS Config。
- 「**多くのアカウントに、同じ設定を配る**」なら CloudFormation StackSets。
- 道具が何であっても、**最小権限・削除保護・バックアップ・環境の分離** の考え方は同じ。

[← 10 後片付け](10-cleanup.md) ｜ [目次](../README.md) ｜ [次へ：確認テスト →](quiz.md)
