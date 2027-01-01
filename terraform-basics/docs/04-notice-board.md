# 04 掲示板を作る

[← 03 最初の apply](03-first-apply.md) ｜ [目次](../README.md) ｜ [次へ：05 安全な変更 →](05-safe-changes.md)

## この章のゴール

- **DynamoDB の表・IAM ロール・Lambda・HTTP API** を Terraform で作った
- **data**（読むだけのもの）と resource の違いがわかった
- 実行ロールに、**必要な権限だけ** を書いた
- ブラウザで、掲示板のページを開いた
- コードを 1 行直して、`plan` に `~`（その場で変える）が出るのを見た

---

> [!WARNING]
> この章で、**認証のない API** がインターネットに公開されます。読むだけで、受け付ける数も絞りますが、実習が終わったら、その日のうちに [10 後片付け](10-cleanup.md) を行ってください。時間課金のものはありません。

`work/` フォルダで続けます。

## 1. 変数を足す

`work/variables.tf` の最後に、4 つ足します。

```hcl
variable "memory_size" {
  description = "Lambda のメモリ（MB）"
  type        = number
  default     = 256
}

variable "log_retention_days" {
  description = "ログを残す日数"
  type        = number
  default     = 7
}

variable "rate_limit" {
  description = "API が 1 秒あたりに受け付けるリクエストの数"
  type        = number
  default     = 10
}

variable "protect_data" {
  description = "true にすると、表とバケットを消えにくくする（本番用）"
  type        = bool
  default     = false
}
```

`locals.tf` は、次のように書きかえます。

```hcl
locals {
  name = "hinata-${var.environment}"

  # API の道（ルート）の一覧。増やすときは、ここに 1 行足す
  routes = toset([
    "GET /",
    "GET /notices",
    "GET /notices/{noticeId}",
  ])
}
```

`routes` は、掲示板の道の一覧です。`for_each` に渡すので、`toset(…)` で集まり（set）にしています。

## 2. お知らせの表：storage.tf

`storage.tf` の `force_destroy` の行を、変数を使う形に直します。

```hcl
  force_destroy = !var.protect_data # true なら、中身が残っていても消せる
```

`!` は「反対」です。`protect_data` が `false`（守らない）なら、`force_destroy` は `true` になります。いまの値と同じなので、本物は変わりません。

最後に、表を足します。

```hcl
# ④ お知らせを入れる表
resource "aws_dynamodb_table" "notices" {
  name         = "${local.name}-notices"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "noticeId"

  attribute {
    name = "noticeId"
    type = "S"
  }

  deletion_protection_enabled = var.protect_data

  point_in_time_recovery {
    enabled = var.protect_data
  }
}
```

- `PAY_PER_REQUEST` は、使った分だけ払う **オンデマンド** です。
- `attribute` に書くのは、**キーに使う項目だけ** です。`title` や `body` は書きません。DynamoDB は、キー以外の項目を自由に入れられるからです。
- 削除保護（`deletion_protection_enabled`）と、ポイントインタイムリカバリ（過去の好きな時点に戻す機能）は、練習用では使いません。07 章の本番用で使います。

## 3. Lambda とその権限：lambda.tf

`work/lambda.tf` を作ります。長いので、分けて説明します。

### ① コードを zip にする

```hcl
# ① Lambda のコードを zip にする（手元の PC で行われる）
data "archive_file" "api" {
  type        = "zip"
  source_dir  = "${var.app_dir}/lambda/notice_api"
  output_path = "${path.root}/.build/${local.name}-api.zip"
  excludes    = ["__pycache__"]
}
```

`data` は **読むだけのもの** です。ここでは、手元のフォルダを zip にして、その中身から計算した値（ハッシュ）を読みます。AWS には何も作りません。`archive` という別の provider を使うので、`versions.tf` の `required_providers` の中に足します。

```hcl
    archive = {
      source  = "hashicorp/archive"
      version = "~> 2.7"
    }
```

`path.root` は「コマンドを実行しているフォルダ」です。zip は `work/.build/` にできます。

### ② ログの入れ物

```hcl
# ② ログの入れ物。自分で作ると、残す日数を決められ、destroy で一緒に消える
resource "aws_cloudwatch_log_group" "api" {
  name              = "/aws/lambda/${local.name}-api"
  retention_in_days = var.log_retention_days
}
```

書かなくても、Lambda が自分でロググループを作ります。ただし、そうしてできたものは **Terraform の state に入らない** ので、残す日数が「無期限」になり、`destroy` でも消えません。

### ③④ 実行ロールと権限

```hcl
# ③ Lambda が引き受ける実行ロール
resource "aws_iam_role" "api" {
  name = "${local.name}-api-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRole"
      Principal = { Service = "lambda.amazonaws.com" }
    }]
  })
}

# ④ ロールに付ける権限。読むだけ・この表とこのバケットだけ
resource "aws_iam_role_policy" "api" {
  name = "read-notices"
  role = aws_iam_role.api.name

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["dynamodb:GetItem", "dynamodb:Scan"]
        Resource = aws_dynamodb_table.notices.arn
      },
      {
        Effect   = "Allow"
        Action   = "s3:GetObject"
        Resource = "${aws_s3_bucket.flyers.arn}/*"
      },
      {
        Effect   = "Allow"
        Action   = ["logs:CreateLogStream", "logs:PutLogEvents"]
        Resource = "${aws_cloudwatch_log_group.api.arn}:*"
      },
    ]
  })
}
```

- ③ の `assume_role_policy` は **信頼ポリシー**：「Lambda のサービスが、このロールを使ってよい」
- ④ の `policy` は **許可ポリシー**：「このロールで、何をしてよいか」

`jsonencode({ … })` は、HCL の形を JSON の文字に直す関数です。IAM のポリシーは JSON で書く決まりですが、これを使うと、`aws_dynamodb_table.notices.arn` のような **参照** をそのまま入れられます。

> [!IMPORTANT]
> `Resource = "*"` とは書きません。**この表・このバケット・このロググループだけ** に絞っています。書きこみの操作（`PutItem` など）も入れていません。CDK の `grants.readData()` が裏でしてくれたことを、Terraform では **自分で 1 行ずつ** 書きます。手間はかかりますが、何を許したかが、はっきり見えます。

### ⑤ 関数

```hcl
# ⑤ Lambda 関数
resource "aws_lambda_function" "api" {
  function_name = "${local.name}-api"
  role          = aws_iam_role.api.arn
  runtime       = "python3.13"
  architectures = ["arm64"]
  handler       = "app.handler"
  memory_size   = var.memory_size
  timeout       = 10

  filename         = data.archive_file.api.output_path
  source_code_hash = data.archive_file.api.output_base64sha256

  environment {
    variables = {
      TABLE_NAME    = aws_dynamodb_table.notices.name
      FLYERS_BUCKET = aws_s3_bucket.flyers.id
      STAGE_LABEL   = var.environment
    }
  }

  logging_config {
    log_format = "Text"
    log_group  = aws_cloudwatch_log_group.api.name
  }

  # ⑥ 権限が付いてから、関数を作る
  depends_on = [aws_iam_role_policy.api]
}
```

- `source_code_hash`：zip の中身の印です。**これがないと、`app.py` を直しても、Terraform は変化に気づきません**。
- `environment`：関数に渡す環境変数です。表の名前を、コードに直接書かずに済みます。
- ⑥ `depends_on`：ふつう、順番は参照から自動で決まります。ところが、関数は「④の権限」を直接は参照していません。**参照がないのに順番が必要なとき** だけ、`depends_on` で教えます。

## 4. 入り口：api.tf

`work/api.tf` を作ります。

```hcl
# ① インターネットからの入り口（HTTP API）
resource "aws_apigatewayv2_api" "notices" {
  name          = "${local.name}-api"
  protocol_type = "HTTP"
}

# ② API と Lambda をつなぐ
resource "aws_apigatewayv2_integration" "lambda" {
  api_id                 = aws_apigatewayv2_api.notices.id
  integration_type       = "AWS_PROXY"
  integration_uri        = aws_lambda_function.api.invoke_arn
  integration_method     = "POST"
  payload_format_version = "2.0"
}

# ③ 道（ルート）を、一覧の数だけ作る
resource "aws_apigatewayv2_route" "get" {
  for_each = local.routes

  api_id    = aws_apigatewayv2_api.notices.id
  route_key = each.value
  target    = "integrations/${aws_apigatewayv2_integration.lambda.id}"
}

# ④ 公開する段階（ステージ）と、受け付ける数の制限
resource "aws_apigatewayv2_stage" "default" {
  api_id      = aws_apigatewayv2_api.notices.id
  name        = "$default"
  auto_deploy = true

  default_route_settings {
    throttling_rate_limit  = var.rate_limit
    throttling_burst_limit = var.rate_limit * 2
  }
}

# ⑤ 「この API からなら、関数を呼んでよい」という許可
resource "aws_lambda_permission" "api" {
  statement_id  = "AllowHttpApi"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.api.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.notices.execution_arn}/*/*"
}
```

| 番号 | ポイント |
|---|---|
| ② | `integration_uri` には、`arn` ではなく **`invoke_arn`** を使う。`payload_format_version = "2.0"` を忘れると、既定の 1.0 になり、`event` の形が変わる。`app.py` は、どの道で呼ばれたかがわからず、いつも 404（`その道はありません`）を返す |
| ③ | `for_each` で 3 つのルートができる。アドレスは `aws_apigatewayv2_route.get["GET /notices"]` のようになる |
| ④ | `$default` は、URL の後ろに段階の名前が付かない、特別なステージ。1 秒 10 回・瞬間 20 回まで |
| ⑤ | **これがないと、API は 500 エラーになる**。API Gateway に「この関数を呼んでよい」と許可する、Lambda 側の設定（リソースベースのポリシー） |

> [!NOTE]
> ⑤ の `source_arn` は、「**この API から** のときだけ」という条件です。書かないと、ほかの API からも呼べる許可になってしまいます。

## 5. 出力：outputs.tf

`work/outputs.tf` を、次の内容にします。

```hcl
output "api_url" {
  description = "掲示板の URL"
  value       = "${aws_apigatewayv2_api.notices.api_endpoint}/"
}

output "table_name" {
  description = "お知らせの表の名前"
  value       = aws_dynamodb_table.notices.name
}

output "flyers_bucket_name" {
  description = "チラシのバケットの名前"
  value       = aws_s3_bucket.flyers.id
}

output "function_name" {
  description = "Lambda 関数の名前"
  value       = aws_lambda_function.api.function_name
}
```

## 6. init・plan・apply

新しい provider（`archive`）を足したので、もう一度 `init` が必要です。

```bash
terraform init
terraform fmt
terraform validate
terraform plan
```

```text
data.archive_file.api: Reading...
data.archive_file.api: Read complete after 0s [id=…]
…
Plan: 12 to add, 0 to change, 0 to destroy.
```

12 個の中身は、表・ロググループ・ロール・権限・関数・API・つなぎ・ルート 3 つ・ステージ・呼び出しの許可です。**`0 to change, 0 to destroy`** を、必ず確かめてください。数が合わないときは、`steps/04-api/` と見比べます。

```bash
terraform apply
```

1 分ほどで終わり、`api_url` が出ます。

> [!TIP]
> Terraform は、関係のないものどうしを **同時に** 作ります（既定では 10 個まで）。表・ロール・API がいっせいに `Creating...` になり、関数はその後に始まる様子を見てみましょう。順番は、参照から決まっています。

## 7. 開いてみる

`api_url` の URL を、ブラウザで開きます。後から見たいときは、次のコマンドです。

```bash
terraform output
terraform output -raw api_url
```

「まだお知らせがありません」と出れば、API・Lambda・表がつながっています。お知らせを入れましょう（02 章の仮想環境を有効にしておきます）。

```bash
python ../tools/notices.py put
python ../tools/notices.py list
```

```text
hinata-practice-notices に 4 件入れました
n001  2027-01-05  冬のお茶会
n002  2027-01-08  星空の見かた教室
n003  2027-01-12  本の交換会
n004  2027-01-15  体育館の床の点検
hinata-practice-notices：合計 4 件
```

ブラウザを読みこみ直すと、チラシの画像つきで 4 件出ます。URL の後ろに `notices` や `notices/n001` を付けると、JSON が返ります。

> [!IMPORTANT]
> **お知らせのデータは、Terraform で入れませんでした**。Terraform には `aws_dynamodb_table_item` というリソースもあります。しかし、毎日変わるデータまで Terraform で管理すると、だれかが書きこむたびに「設定と違う」となり、`apply` で元に戻してしまいます。**入れ物は Terraform、中身はアプリ** と分けるのが基本です。

## 8. 1 行直して、変化を見る

`app/lambda/notice_api/app.py` をエディターで開き、`CENTER_NAME = "ひなた台市民センター"` を、`"ひなた台市民センター（練習）"` に直して保存します。

```bash
terraform plan
```

```text
  # aws_lambda_function.api will be updated in-place
  ~ resource "aws_lambda_function" "api" {
        id               = "hinata-practice-api"
      ~ last_modified    = "2027-…" -> (known after apply)
      ~ source_code_hash = "…" -> "…"
        …
    }

Plan: 0 to add, 1 to change, 0 to destroy.
```

`~` と **`updated in-place`**（その場で変える）が出ました。`terraform apply` をして、ブラウザで確かめます。終わったら、`app.py` を元に戻して、もう一度 `apply` します。

> [!NOTE]
> **CDK の `cdk watch` のように、保存のたびに反映する機能は、Terraform にはありません**。Lambda のコードだけを何度も直すときは、手元でテストしてから `apply` するか、コードの配布を別の道具に分けます。

## 9. 順番を絵で見る（時間があれば）

```bash
terraform graph -format=mermaid
```

リソースのつながりが、**Mermaid** という図の書き方で出ます（Terraform 1.16 以上）。出てきた文字を [Mermaid Live Editor](https://mermaid.live/) などに貼ると、図になります。外のサイトに貼るときは、社内の構成を貼らないように気をつけてください。この教材の練習用なら、かまいません。

---

## ✅ チェックリスト

- [ ] `12 to add, 0 to change, 0 to destroy` を確かめてから `apply` した
- [ ] ブラウザで、お知らせが 4 件出た
- [ ] `source_code_hash` と `depends_on` が何のためにあるかを言える
- [ ] `app.py` を直すと `~` が出た。元に戻して、もう一度 `apply` した
- [ ] 最後に `plan` が `No changes` になった

## 💡 考えてみよう

- `aws_lambda_permission` を書き忘れたら、`validate` や `plan` で気づけるでしょうか。
- チラシの画像は非公開のバケットにあるのに、なぜブラウザで見えるのでしょうか。

<details>
<summary>解答例</summary>

- 気づけません。文法としては正しく、作ることもできるからです。**動かしてはじめて**、500 エラーになります。Terraform が確かめるのは「書いたとおりに作れるか」で、「正しく動くか」ではありません。
- Lambda が、実行ロールの `s3:GetObject` の権限を使って、**5 分だけ見られる URL**（署名付き URL）を作り、ページに入れているからです。バケットは非公開のままです。

</details>

## 📝 SAA 試験のポイント

- Lambda の権限は 2 種類。**実行ロール**（関数が何をできるか）と、**リソースベースのポリシー**（だれが関数を呼べるか）。
- 実行ロールは **最小権限** で。操作とリソースの両方を絞る。
- **署名付き URL** は、非公開のオブジェクトを、期限つきで見せる方法。
- API Gateway の **スロットリング** は、後ろの Lambda や表を、急なアクセスから守る。
- DynamoDB の **オンデマンド** は、アクセスの量が読めないときに向く。

[← 03 最初の apply](03-first-apply.md) ｜ [目次](../README.md) ｜ [次へ：05 安全な変更 →](05-safe-changes.md)
