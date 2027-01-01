# 07 モジュールと環境分け

[← 06 state](06-state.md) ｜ [目次](../README.md) ｜ [次へ：08 ドリフトとテスト →](08-drift-test.md)

## この章のゴール

- 掲示板の設定を、**モジュール**（使い回せる部品）にまとめた
- `moved` を使い、**本物を 1 つも作り直さずに** 引っ越した
- 同じモジュールから、**本番用の環境** を作った
- 環境を **フォルダ** で分ける方法と、**ワークスペース** の違いを言える

---

## 1. なぜモジュールにするのか

いまの `work/` は、練習用の環境が 1 つだけです。本番用も作りたいとき、ファイルを全部コピーすると、**直すたびに 2 か所** を直すことになり、いつかずれます。

そこで、掲示板ひとそろいを **モジュール** にします。

![モジュールと環境の分け方](../images/module-envs.svg)

| ことば | 意味 |
|---|---|
| **ルートモジュール** | `terraform` のコマンドを実行するフォルダ。provider と backend は、ここに書く |
| **子モジュール** | ルートから呼ばれる部品。`variable` が入り口、`output` が出口 |

実は、いままで書いていた `work/` も「ルートモジュール」でした。Terraform では、**`.tf` が入ったフォルダは、全部モジュール** です。CDK でいえば、自作の **Construct** に当たります。

## 2. ファイルを動かす

`work/` で行います。まず、入れ物のフォルダを作り、**6 つのファイル** を動かします。中身は変えません。

```bash
mkdir modules
mkdir modules/notice_board
mv storage.tf modules/notice_board/
mv lambda.tf modules/notice_board/
mv api.tf modules/notice_board/
mv locals.tf modules/notice_board/
mv variables.tf modules/notice_board/
mv outputs.tf modules/notice_board/
```

`work/` に残るのは、`versions.tf`・`provider.tf`・`backend.tf` です。

### モジュールの入り口を整える

`modules/notice_board/variables.tf` の、`environment` と `app_dir` の **`default` の行を消します**。この 2 つは、呼ぶ側が必ず決めるべき値だからです。

`modules/notice_board/versions.tf` を新しく作ります。

```hcl
# モジュールには、必要な版の「下の限り」だけを書く。provider の設定（リージョンなど）は書かない
terraform {
  required_version = ">= 1.15.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = ">= 6.50"
    }
    archive = {
      source  = "hashicorp/archive"
      version = ">= 2.7"
    }
  }
}
```

> [!IMPORTANT]
> モジュールの中に **`provider "aws" { … }` は書きません**。リージョンやタグは、使う側が決めることだからです。中に書いてしまうと、そのモジュールは `for_each` や `count` で増やせなくなり、消すときにも困ります。

### ルートから呼ぶ

`work/main.tf` を作ります。

```hcl
locals {
  environment = "practice"
}

module "notice_board" {
  source = "./modules/notice_board"

  environment = local.environment
  app_dir     = "../app"
}
```

`source` は、モジュールの場所です。`./` で始めると、同じフォルダの中という意味になります。

`work/provider.tf` は、`var.environment` がなくなったので、1 か所だけ直します。

```hcl
      Environment = local.environment
```

`work/outputs.tf` を新しく作ります。モジュールの出力は、**ルートでもう一度 `output` に書かないと**、画面に出ません。

```hcl
output "api_url" {
  value = module.notice_board.api_url
}

output "table_name" {
  value = module.notice_board.table_name
}

output "flyers_bucket_name" {
  value = module.notice_board.flyers_bucket_name
}

output "function_name" {
  value = module.notice_board.function_name
}
```

## 3. 引っ越しを伝える：moved.tf

このまま `plan` すると、どうなるでしょうか。モジュールの部品が増えたので、先に `init` が必要です。

```bash
terraform init
terraform plan
```

```text
Plan: 17 to add, 0 to change, 17 to destroy.
```

05 章で見た、あの予定です。アドレスが `aws_s3_bucket.flyers` から `module.notice_board.aws_s3_bucket.flyers` に変わったので、**全部が別のもの** に見えています。**`apply` してはいけません**。

`work/moved.tf` を作り、13 個の引っ越しを書きます。長いので、`steps/07-module/moved.tf` を **コピー** してください。

```bash
cp ../steps/07-module/moved.tf .
```

```hcl
# 引っ越しの記録：「同じものの住所が変わった」と Terraform に伝える
moved {
  from = aws_s3_bucket.flyers
  to   = module.notice_board.aws_s3_bucket.flyers
}

moved {
  from = aws_s3_bucket_public_access_block.flyers
  to   = module.notice_board.aws_s3_bucket_public_access_block.flyers
}
…
```

`for_each` で作ったもの（画像 3 枚・ルート 3 つ）は、`aws_s3_object.flyer` のように **`[ ]` なしで 1 つ** 書けば、全部がまとめて引っ越します。だから、本物は 17 個でも、`moved` は 13 個です。

```bash
terraform fmt -recursive
terraform validate
terraform plan
```

```text
  # aws_apigatewayv2_api.notices has moved to module.notice_board.aws_apigatewayv2_api.notices
  …
Plan: 0 to add, 0 to change, 0 to destroy.
```

**0・0・0** になったら、`terraform apply` です。

> [!TIP]
> 0 にならないときは、`plan` に残っている `#` の行を見ます。`will be created` と `will be destroyed` が組になっていたら、その `moved` が足りないか、名前がまちがっています。`will be updated in-place` なら、モジュールに渡す値が前と違います。完成形は `steps/07-module/` にあります。

ブラウザで、掲示板が前と同じように動くことを確かめてください。お知らせも 4 件のままです。

## 4. 本番用の環境を作る

いよいよ本番用です。完成形の `terraform/` フォルダを使います。中を見てみましょう。

```text
terraform/
├── modules/notice_board/   ← いま作ったものと同じ中身
└── envs/
    ├── dev/    main.tf・versions.tf・outputs.tf
    └── prod/   main.tf・versions.tf・outputs.tf
```

`terraform/envs/prod/main.tf`：

```hcl
# 後片付けのときだけ、-var で false にする
variable "protect_data" {
  type    = bool
  default = true
}

# 本番用：データを守り、ログを長く残す
module "notice_board" {
  source = "../../modules/notice_board"

  environment        = "prod"
  app_dir            = "../../../app"
  memory_size        = 512
  log_retention_days = 30
  rate_limit         = 50
  protect_data       = var.protect_data
}
```

`terraform/envs/dev/main.tf` も開いて、見比べてください。**違いが、数行だけ** で読めます。

| | 練習用・開発用 | 本番用 |
|---|---|---|
| メモリ | 256 MB | 512 MB |
| ログを残す日数 | 7 日 | 30 日 |
| 1 秒あたりの受け付け | 10 回 | 50 回 |
| 表の削除保護・ポイントインタイムリカバリ | なし | **あり** |
| 中身のあるバケットの削除 | できる | **できない** |
| state の場所 | `practice/…`・`dev/…` | **`prod/terraform.tfstate`** |

作ります。

```bash
cd ../terraform/envs/prod
terraform init "-backend-config=../../../state.s3.tfbackend"
terraform plan
```

`17 to add` を確かめ、`terraform apply` します。終わったら、お知らせを入れて、`api_url` を開きます。

```bash
terraform apply
python ../../../tools/notices.py put --env prod
terraform output -raw api_url
```

ページの上の「環境：」が **`prod`** になっています。練習用の URL も開いて、2 つが別々に動いていることを見ておきましょう。

> [!NOTE]
> `envs/dev` は、読むだけでかまいません。作ってみたい人は、同じ手順（`cd ../dev` から）で作れます。その場合は、10 章で忘れずに消してください。

### 本番の守りは、どう働くか

いま `terraform destroy` をすると、どうなるでしょうか（**実行しないでください**）。

DynamoDB の表は、削除保護があるので消せません。ところが Terraform は、**消せるものから順番に消していき**、表のところでエラーになって止まります。つまり、**データは守られますが、API と Lambda は消えてしまいます**。

> [!IMPORTANT]
> 削除保護は「データの最後の砦」です。掲示板が止まることまでは、防いでくれません。だから本番では、**人の手元から `destroy` や `apply` ができない** ようにします（08 章の CI/CD）。

`work/` に戻っておきます。

```bash
cd ../../../work
```

## 5. 環境の分け方をくらべる

Terraform には、**ワークスペース** という機能もあります。同じフォルダのまま、state だけを切りかえるものです（`terraform workspace new dev`）。

| | フォルダで分ける（この教材） | ワークスペース |
|---|---|---|
| 設定の違い | それぞれの `main.tf` を読めばわかる | `terraform.workspace` の条件分岐になりやすい |
| いまどの環境か | **フォルダの場所** でわかる | コマンドで確かめないとわからない |
| 認証情報・権限を分ける | できる（backend も別にできる） | **向いていない**（同じ backend を使う） |
| 向いている使い方 | 開発用と本番用 | 同じ形の、一時的な試し用のコピー |

公式のドキュメントにも、**別々の認証情報やアクセスの制御が必要な環境には、ワークスペースは向かない** と書かれています。「本番のつもりで開発用に `apply` した」「その逆」という事故を防ぐためにも、本番はフォルダで分けます。

> [!TIP]
> 実際の会社では、さらに **AWS アカウントごと** 分けます。まちがいの影響が、ほかの環境に届かなくなるからです。くわしくは「[複数アカウントを安全に管理しよう](../../multi-account-governance/README.md)」で扱います。

## 6. モジュールとのつきあい方

- **小さすぎるモジュールを作らない**：`aws_s3_bucket` を 1 つ包むだけのモジュールは、覚えることが増えるだけです。「一緒に作って、一緒に消すもの」をまとめます。
- **何でも変数にしない**：環境で変わるものだけを `variable` にします。残りは、中で決めてしまいます。
- **インターネットのモジュールを使うとき**：Terraform Registry には、たくさんの公開モジュールがあります。便利ですが、**他人のコードを、あなたの権限で動かす** ことになります。中を読み、**版を固定** します。

```hcl
module "vpc" {
  source  = "terraform-aws-modules/vpc/aws"
  version = "X.Y.Z" # 使うときに、公開されている版を確かめて固定する
  # …
}
```

> [!CAUTION]
> `.terraform.lock.hcl` が記録するのは **provider の版だけ** です。**モジュールの版は記録されません**。`version` を書かないと、`init` したときの最新のものが入ります。

---

## ✅ チェックリスト

- [ ] `moved` の前に `17 to add, 17 to destroy` を見て、`apply` しなかった
- [ ] `moved.tf` を足して、0・0・0 を確かめてから `apply` した
- [ ] 本番用の環境ができ、`環境：prod` と出た
- [ ] 練習用と本番用の state が、S3 の別々の場所にある
- [ ] ワークスペースが本番の分離に向かない理由を言える

## 💡 考えてみよう

- `work/modules/notice_board` と `terraform/modules/notice_board` は、同じ中身の 2 つのコピーです。本当の仕事では、どうするべきでしょうか。
- 開発用では動いたのに、本番用で動かないことがあります。同じモジュールを使っているのに、どんな違いが原因になるでしょうか。

<details>
<summary>解答例</summary>

- **1 つだけ** にします。全部の環境が同じモジュールを参照するか、モジュールだけを別のリポジトリに置いて、版の番号（Git のタグなど）で使います。この教材では、章ごとに見比べられるように、わざとコピーを置いています。
- 渡す値の違い（メモリ・制限の数）、データの量、アカウントごとの上限や権限の違いなどです。**違いを `envs/` の数行に集めておく** と、探す場所が少なくて済みます。

</details>

## 📝 SAA 試験のポイント

- CloudFormation で部品を使い回す方法は **ネストされたスタック** と **モジュール**。多くのアカウントやリージョンに配るのは **StackSets**。
- 環境の分離は **アカウントを分ける** のがいちばん強い。
- **ポイントインタイムリカバリ** は、DynamoDB の表を、最大 35 日前までの好きな時点に、**新しい表として** 戻す。
- 削除保護とバックアップは、**両方** 使う。役割が違う。

[← 06 state](06-state.md) ｜ [目次](../README.md) ｜ [次へ：08 ドリフトとテスト →](08-drift-test.md)
