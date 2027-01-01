# 03 最初の apply

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 掲示板を作る →](04-notice-board.md)

## この章のゴール

- provider と **版の固定** を書き、`terraform init` をした
- `plan` を読んでから `apply` し、**S3 のバケット** を作った
- `for_each` で、チラシの画像を 3 枚まとめて置いた
- **state** のファイルができたことを見た
- もう一度 `plan` して、`No changes` と出る意味がわかった

---

> [!NOTE]
> この章から、**`work/` フォルダ** に自分でファイルを作ります。`.tf` ファイルは、**同じフォルダのものが全部つながって、1 つの設定** になります。ファイルの名前や分け方は、動きに関係ありません。人が探しやすいように分けます。

```bash
cd work
```

## 1. 版を決める：versions.tf

`work/versions.tf` を作り、次のとおり書きます。

```hcl
terraform {
  # ① Terraform 本体の版。1.15 から、S3 の state でも aws login が使える
  required_version = ">= 1.15.0"

  # ② 使う provider（クラウドごとの部品）と、その版
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.50"
    }
  }
}
```

① `required_version` は、**Terraform 本体** の版の条件です。古い Terraform で実行すると、ここで止まります。

② `required_providers` は、使う **provider** と版の条件です。`source` の `hashicorp/aws` は、[Terraform Registry](https://registry.terraform.io/providers/hashicorp/aws/latest) という公開の置き場所での名前です。

版の条件の書き方は、次のとおりです。

| 書き方 | 入ってよい版 | 考え方 |
|---|---|---|
| `"~> 6.50"` | 6.50 以上、**7.0 未満** | いちばん右の数字だけが増えてよい。環境の設定では、これがおすすめ |
| `"~> 6.50.0"` | 6.50.0 以上、6.51 未満 | もっと厳しい |
| `">= 6.50"` | 6.50 以上なら、いくつでも | モジュール（07 章）で使う |
| `"6.75.0"` | 6.75.0 だけ | 完全に固定 |

> [!IMPORTANT]
> provider の **いちばん左の数字**（メジャーバージョン）が上がると、引数の名前や動きが変わることがあります。上の限りを書かないと、ある日とつぜん動かなくなります。

## 2. つなぎ先を決める：provider.tf

```hcl
provider "aws" {
  region = "ap-northeast-1"

  # ここに書いたタグは、この provider で作るもの全部に付く
  default_tags {
    tags = {
      Project     = "terraform-basics"
      Environment = var.environment
      ManagedBy   = "terraform"
    }
  }
}
```

- `region`：作る場所。東京です。
- `default_tags`：ここに書いたタグが、**全部のリソースに付きます**。「だれの、何のためのものか」が後からわかるので、最初に書いておきます。

認証情報は、どこにも書いていません。02 章で用意したものが、自動で使われます。

> [!TIP]
> 本番では、`allowed_account_ids = ["123456789012"]` のように、**作ってよいアカウントの番号** を書いておくと、まちがったアカウントにつながっているときに、そこで止まります。

## 3. 変数と、組み立てた名前：variables.tf と locals.tf

`work/variables.tf`：

```hcl
variable "environment" {
  description = "環境の名前。リソースの名前とタグに使う"
  type        = string
  default     = "practice"

  validation {
    condition     = can(regex("^[a-z][a-z0-9]{1,9}$", var.environment))
    error_message = "environment は、英小文字で始まる 2〜10 文字の英小文字と数字にしてください。"
  }
}

variable "app_dir" {
  description = "Lambda のコードとチラシの画像が入ったフォルダ"
  type        = string
  default     = "../app"
}
```

`validation` は、渡された値の検査です。`Prod!` のような、名前に使えない値が来たら、**AWS に送る前に** 止めます。`can(…)` は「エラーにならずに計算できるか」、`regex` は「文字の形が合うか」を調べる関数です。

`work/locals.tf`：

```hcl
locals {
  name = "hinata-${var.environment}"
}
```

これで、`local.name` は `hinata-practice` になります。

## 4. バケットを作る：storage.tf

まず、①と②だけを書きます。`work/storage.tf`：

```hcl
# ① チラシの画像を置くバケット。名前の後ろに、重ならない文字が自動で付く
resource "aws_s3_bucket" "flyers" {
  bucket_prefix = "${local.name}-flyers-"
  force_destroy = true # 中身が残っていても消せる（練習用）
}

# ② まちがって公開しないための設定
resource "aws_s3_bucket_public_access_block" "flyers" {
  bucket = aws_s3_bucket.flyers.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}
```

- **`bucket_prefix`**：S3 のバケットの名前は、世界中で重なってはいけません。最初の部分だけを決めて、後ろは Terraform に付けてもらいます。
- **`force_destroy`**：中身のあるバケットは、ふつうは消せません。練習用なので、中身ごと消せるようにします。本番では `false` です。
- ② の `bucket = aws_s3_bucket.flyers.id` が、**参照** です。「①のバケットの ID を、ここに入れる」という意味です。

> [!IMPORTANT]
> 参照には、もう 1 つ大事な働きがあります。「②は①を使うから、**①を先に作る**」という **順番** を、Terraform が自動で決めてくれます。ファイルの中で上に書いたか下に書いたかは、関係ありません。

`work/outputs.tf`：

```hcl
output "flyers_bucket_name" {
  description = "チラシのバケットの名前"
  value       = aws_s3_bucket.flyers.id
}
```

## 5. init：部品を入れる

```bash
terraform init
```

```text
Initializing the backend...
Initializing provider plugins...
- Finding hashicorp/aws versions matching "~> 6.50"...
- Installing hashicorp/aws v6.75.0...
- Installed hashicorp/aws v6.75.0 (signed by HashiCorp)
Terraform has created a lock file .terraform.lock.hcl to record the provider
selections it made above. …

Terraform has been successfully initialized!
```

版の番号は、そのときの新しいものになります。`work/` に、2 つのものが増えました。

| 増えたもの | 中身 | 人と共有するか |
|---|---|---|
| `.terraform/` | 入れた provider。大きい | しない（`init` でまた入る） |
| `.terraform.lock.hcl` | **選ばれた provider の版** と、中身が本物かを確かめる値 | **する**（Git に入れる） |

`.terraform.lock.hcl` があると、次の人が `init` したとき、**同じ版** が入ります。新しい版にしたいときは、`terraform init -upgrade` を使い、ロックファイルの変化を見直してから共有します。Node.js の `package-lock.json` と同じ考え方です。

> [!NOTE]
> Windows と Mac など、違う種類の PC の人が混ざるチームでは、`terraform providers lock -platform=windows_amd64 -platform=darwin_arm64 -platform=linux_amd64` で、全員の分の値を先に書いておくと、ロックファイルが何度も変わるのを防げます。

## 6. fmt と validate：形とまちがいを確かめる

```bash
terraform fmt
terraform validate
```

- `fmt` は、字下げや `=` の位置をそろえます。直したファイルの名前が出ます。何も出なければ、もうそろっています。
- `validate` は、引数の名前のまちがい・参照先がないこと・型の違いを探します。

```text
Success! The configuration is valid.
```

わざとまちがえてみましょう。`storage.tf` の `force_destroy` を `force_destory` にして、`terraform validate` を実行します。

```text
│ Error: Unsupported argument
│
│   on storage.tf line 4, in resource "aws_s3_bucket" "flyers":
│    4:   force_destory = true # 中身が残っていても消せる（練習用）
│
│ An argument named "force_destory" is not expected here. Did you mean
│ "force_destroy"?
```

**ファイル名と行の番号** が出ます。エラーは、まずここを読みます。確かめたら、元に戻してください。

> [!NOTE]
> `validate` は、AWS につなぎません。「その名前のバケットがもうある」「権限が足りない」といったことは、わかりません。

## 7. plan：予定を見る

```bash
terraform plan
```

```text
Terraform used the selected providers to generate the following execution
plan. Resource actions are indicated with the following symbols:
  + create

Terraform will perform the following actions:

  # aws_s3_bucket.flyers will be created
  + resource "aws_s3_bucket" "flyers" {
      + arn           = (known after apply)
      + bucket        = (known after apply)
      + bucket_prefix = "hinata-practice-flyers-"
      + force_destroy = true
      …
    }

  # aws_s3_bucket_public_access_block.flyers will be created
  …

Plan: 2 to add, 0 to change, 0 to destroy.

Changes to Outputs:
  + flyers_bucket_name = (known after apply)
```

読む順番は、次のとおりです。

1. **最後の `Plan:` の行**：作る・変える・消す数。思った数と合っているか
2. **`#` で始まる行**：どれが、どうなるか
3. **中身**：気になるものだけ、値を確かめる

`(known after apply)` は、「作ってみないとわからない値」です。バケットの名前の後ろの部分は、まだ決まっていません。

## 8. apply：本物を作る

```bash
terraform apply
```

同じ予定がもう一度出て、確認を求められます。

```text
Do you want to perform these actions?
  Terraform will perform the actions described above.
  Only 'yes' will be accepted to approve.

  Enter a value: yes
```

`yes` と入力します。

```text
aws_s3_bucket.flyers: Creating...
aws_s3_bucket.flyers: Creation complete after 2s [id=hinata-practice-flyers-2027…]
aws_s3_bucket_public_access_block.flyers: Creating...
aws_s3_bucket_public_access_block.flyers: Creation complete after 1s [id=hinata-practice-flyers-2027…]

Apply complete! Resources: 2 added, 0 changed, 0 destroyed.

Outputs:

flyers_bucket_name = "hinata-practice-flyers-2027…"
```

コンソールの **S3** を開き、`hinata-practice-flyers-` で始まるバケットがあることを確かめます。**プロパティ** タブの **タグ** に、`Project = terraform-basics` が付いています。

> [!WARNING]
> インターネットの記事には `terraform apply -auto-approve`（確認なしで実行）がよく出てきます。**人が手で実行するときは使わないでください**。予定を読む最後の機会がなくなります。

## 9. もう一度 plan：No changes

何も変えずに、もう一度実行します。

```bash
terraform plan
```

```text
No changes. Your infrastructure matches the configuration.
```

**設定と本物が同じなら、何もしません**。この性質を **べき等性**（何度実行しても、同じ結果になること）と呼びます。「バケットを作れ」という手順書なら、2 回目はエラーになるか、2 つできてしまいます。

## 10. for_each で、画像をまとめて置く

`app/flyers/` に、チラシの画像が 3 枚あります。1 枚ずつ `resource` を書くと、増えるたびに書き足さなければなりません。`storage.tf` の最後に、③を足します。

```hcl
# ③ フォルダの中の画像を、1 枚ずつ置く
resource "aws_s3_object" "flyer" {
  for_each = fileset("${var.app_dir}/flyers", "*.svg")

  bucket       = aws_s3_bucket.flyers.id
  key          = each.value
  source       = "${var.app_dir}/flyers/${each.value}"
  etag         = filemd5("${var.app_dir}/flyers/${each.value}")
  content_type = "image/svg+xml"
}
```

| 部分 | 意味 |
|---|---|
| `for_each = fileset(…)` | フォルダの中の `*.svg` の名前の集まり。**その数だけ、リソースができる** |
| `each.value` | いま扱っている 1 つ（例：`tea-party.svg`） |
| `etag = filemd5(…)` | ファイルの中身から計算した値。**中身が変わったら、置き直す** ための印 |

できるもののアドレスは、`aws_s3_object.flyer["tea-party.svg"]` のように、`[ ]` の中に名前が付きます。

```bash
terraform apply
```

`Plan: 3 to add, 0 to change, 0 to destroy.` を確かめて、`yes` と答えます。

> [!NOTE]
> `etag` がないと、画像の中身を直しても、Terraform は気づきません。見ているのは「パスの文字」だけだからです。CDK の `BucketDeployment` は、中身の計算を自動でしてくれます。Terraform は **書いたことだけをする** 道具です。

## 11. state をのぞく

`work/` に、`terraform.tfstate` ができています。これが **state** です。コマンドで見てみましょう。

```bash
terraform state list
```

```text
aws_s3_bucket.flyers
aws_s3_bucket_public_access_block.flyers
aws_s3_object.flyer["book-swap.svg"]
aws_s3_object.flyer["star-class.svg"]
aws_s3_object.flyer["tea-party.svg"]
```

```bash
terraform state show aws_s3_bucket.flyers
```

設定に書かなかった値（`arn`・`region` など）も、全部記録されています。ほかのリソースから `aws_s3_bucket.flyers.arn` と参照できるのは、この記録があるからです。

> [!CAUTION]
> `terraform.tfstate` を、**手で書きかえたり、消したりしないでください**。いまは、このファイルだけが「何を作ったか」を知っています。06 章で、安全な置き場所に引っ越します。この教材の `.gitignore` では、state を Git に入れないようにしてあります。

## 12. うまくいかないとき

| 表示 | 原因と、すること |
|---|---|
| `No valid credential sources found` | サインインの期限切れ、またはプロファイルの指定忘れ。02 章の 3 節をもう一度 |
| `Unsupported Terraform Core version` | Terraform が古い。02 章の 4 節で新しくする |
| `Inconsistent dependency lock file` | `required_providers` を変えた後に `init` をしていない。`terraform init` |
| `Error: Invalid value for variable` | `validation` に合わない値。エラーの文を読む |
| `AccessDenied` | 使っているユーザーの権限が足りない。`aws sts get-caller-identity` で、だれになっているかを見る |

---

## ✅ チェックリスト

- [ ] `.terraform.lock.hcl` ができた
- [ ] `validate` のエラーで、ファイル名と行を読んだ
- [ ] `2 to add` を確かめてから `apply` した
- [ ] 何も変えずに `plan` すると `No changes` と出た
- [ ] `terraform state list` に 5 行出た

## 💡 考えてみよう

- `app/flyers/` に、新しい画像を 1 枚足して `plan` すると、どうなるでしょうか。
- `storage.tf` を `bucket.tf` という名前に変えて `plan` すると、どうなるでしょうか。

<details>
<summary>解答例</summary>

- `1 to add` になります。`for_each` が見るファイルの一覧が 1 つ増えるからです。ほかの 3 枚は変わりません。
- `No changes` です。Terraform は、フォルダの `.tf` を全部つなげて読むので、ファイルの名前は関係ありません。大事なのは、ブロックの **アドレス**（`aws_s3_bucket.flyers`）です。

</details>

## 📝 SAA 試験のポイント

- S3 のバケットの名前は、ほかの人とも重なってはいけない（グローバルな名前空間の場合）。
- **ブロックパブリックアクセス** を全部有効にすると、まちがったポリシーや ACL でも公開されない。
- **タグ** は、費用の分類（コスト配分タグ）・持ち主の確認・権限の条件に使える。
- CloudFormation も同じく **宣言的** で、同じテンプレートなら何度でも同じ形になる。

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 掲示板を作る →](04-notice-board.md)
