# 08 ドリフトとテスト

[← 07 モジュールと環境分け](07-modules.md) ｜ [目次](../README.md) ｜ [次へ：09 CDK と見比べよう →](09-cdk.md)

## この章のゴール

- 手作業の変更（**ドリフト**）を `plan` で見つけ、直した
- `-refresh-only` が何をするかを言える
- `apply` が途中で失敗したときに、**巻き戻らない** ことを知った
- **`terraform test`** を、AWS につながずに動かした
- チームで使うときの流れ（CI/CD）を言える

---

## 1. ドリフトを起こしてみる

**ドリフト**（ずれ）は、本物が、設定と違う形になっていることです。だれかがコンソールで直したときに起きます。

わざと起こします。コンソールの **Lambda** → **関数** → `hinata-practice-api` → **設定** タブ → **一般設定** → **編集** で、**メモリ** を **512** MB にして保存します。次のコマンドでも同じです。

```bash
aws lambda update-function-configuration --function-name hinata-practice-api --memory-size 512 --region ap-northeast-1
```

`work/` で、`plan` を見ます。

```bash
terraform plan
```

```text
  # module.notice_board.aws_lambda_function.api will be updated in-place
  ~ resource "aws_lambda_function" "api" {
        id          = "hinata-practice-api"
      ~ memory_size = 512 -> 256
        …
    }

Plan: 0 to add, 1 to change, 0 to destroy.
```

Terraform は、`plan` のたびに **本物を読みに行きます**。だから、`.tf` を変えていなくても、ずれに気づけます。

> [!NOTE]
> **CDK との違い**：`cdk diff` は、ふつう「前にデプロイしたテンプレート」と比べるので、手作業の変更には気づきません。見つけるには `cdk drift` を使います。Terraform は、**ふだんの `plan` がドリフトの検出を兼ねています**。

## 2. 3 つの直し方

![ドリフトの 3 つの直し方](../images/drift.svg)

### 設定に合わせる（いちばん多い）

```bash
terraform apply
```

`512 -> 256` を確かめて `yes`。本物が、設定のとおりに戻ります。

### 本物に合わせる

「障害の対応で、急いで 512 にした。これからも 512 でいい」という場合です。**`.tf` のほうを 512 に直して**、`plan` が `No changes` になるまで合わせます。いまの `work/` なら、`main.tf` の `module` に `memory_size = 512` を足します（今回は、しなくてかまいません）。

### これからは見ない

ほかの仕組みが、自動で変える値もあります（オートスケーリングが変える台数など）。毎回 `plan` に出ると困るので、見ないように書けます。

```hcl
  lifecycle {
    ignore_changes = [memory_size]
  }
```

> [!WARNING]
> 「`plan` に出てうるさいから」という理由で `ignore_changes` を足すのは、よくない使い方です。**本当の事故にも気づけなくなります**。だれが変える値なのかを、コメントに書いておきましょう。

### -refresh-only：記録だけを新しくする

```bash
terraform plan -refresh-only
```

これは「本物を読んで、**state だけ** を新しくする」予定です。本物も `.tf` も変わりません。「Terraform の外で、何が変わったのか」だけを知りたいときに使います。`.tf` を直さなければ、次のふつうの `plan` には、やはり `512 -> 256` が出ます。

### 見つけられないもの

Terraform が見るのは、**自分が管理しているもの** だけです。だれかがコンソールで、**新しいバケットや、新しいルートを足しても**、`plan` には出ません。「だれが何を作ったか」は、**AWS CloudTrail**（操作の記録）や **AWS Config**（設定の記録）で調べます。

## 3. apply が途中で失敗したら

CloudFormation は、更新に失敗すると、**自動で前の状態に巻き戻します**。Terraform は、**巻き戻しません**。

| 失敗したとき | CloudFormation（CDK） | Terraform |
|---|---|---|
| できたもの | 巻き戻して消す | **そのまま残る**（state にも記録される） |
| 次にすること | 原因を直して、もう一度デプロイ | 原因を直して、もう一度 `apply`。**残りだけ** を実行する |
| 良いところ | 中途半端な状態が残らない | 最初からやり直さなくてよい |
| 困るところ | 巻き戻しに時間がかかる。巻き戻しが失敗することもある | 中途半端な状態で止まる時間がある |

作っている途中で失敗したものには、**tainted**（汚れた）という印が付き、次の `plan` で `is tainted, so must be replaced`（作り直し）と出ることがあります。

> [!IMPORTANT]
> 失敗したら、あわてて `destroy` しないでください。まず、**エラーの文** と、`terraform plan`（何が残っているか）を読みます。たいていは、原因を直してもう一度 `apply` すれば、続きから進みます。

前の形に戻したいときは、**`.tf` を前の版に戻して `apply`** します。だから、`.tf` を Git で管理しておくことが大切です。ただし、消えたデータは戻りません。

## 4. terraform test：決まりを見張る

「本番の表には、必ず削除保護を付ける」という決まりを、人の目だけで守るのは大変です。**テスト** に書いておきます。

`terraform/modules/notice_board/tests/notice_board.tftest.hcl` を開いてください。

```hcl
# AWS につながない、まねの provider を使う。認証情報も料金もいらない
mock_provider "aws" {}

# どの run でも使う値
variables {
  environment = "test"
  app_dir     = "../../../app"
}

run "practice_settings" {
  command = plan

  assert {
    condition     = aws_dynamodb_table.notices.name == "hinata-test-notices"
    error_message = "表の名前は hinata-<環境>-notices のはずです。"
  }

  assert {
    condition     = aws_lambda_function.api.memory_size == 256
    error_message = "何も指定しないときのメモリは 256 MB のはずです。"
  }

  assert {
    condition     = aws_s3_bucket.flyers.force_destroy
    error_message = "練習用のバケットは、中身ごと消せるはずです。"
  }
}
```

| 部分 | 意味 |
|---|---|
| `mock_provider "aws" {}` | **まねの provider**。AWS につながず、`arn` などの値は適当に作る（1.7 以上） |
| `variables { … }` | どのテストでも使う、モジュールへの入力 |
| `run "名前" { … }` | テスト 1 つ |
| `command = plan` | 予定を作るだけ。**書かないと `apply` になる** |
| `assert { … }` | `condition` が正しくなければ、`error_message` を出して失敗 |

> [!CAUTION]
> `command` の既定は **`apply`** です。`mock_provider` を書かずに `apply` のテストを動かすと、**本物の AWS にリソースを作り、終わると消します**。料金がかかり、途中で止めると残ることもあります。この教材のテストは、まねの provider と `plan` だけを使うので、認証情報も料金もいりません。

後半には、次のテストがあります。

```hcl
run "only_get_routes" {
  command = plan

  assert {
    condition     = alltrue([for key in keys(aws_apigatewayv2_route.get) : startswith(key, "GET ")])
    error_message = "認証のない API なので、読むだけ（GET）のルートしか置きません。"
  }
}

run "protected_settings" {
  command = plan

  variables {
    protect_data = true
  }

  assert {
    condition     = aws_dynamodb_table.notices.deletion_protection_enabled
    error_message = "守る環境では、表の削除保護を付けるはずです。"
  }
  …
}
```

最後の `rejects_bad_environment_name` は、`expect_failures` を使って、「**まちがった値が、ちゃんと断られること**」を確かめています。

### 動かす

テストは、モジュールのフォルダで動かします。

```bash
cd ../terraform/modules/notice_board
terraform init
terraform test
```

```text
tests/notice_board.tftest.hcl... in progress
  run "practice_settings"... pass
  run "bucket_is_private"... pass
  run "only_get_routes"... pass
  run "protected_settings"... pass
  run "rejects_bad_environment_name"... pass
tests/notice_board.tftest.hcl... tearing down
tests/notice_board.tftest.hcl... pass

Success! 5 passed, 0 failed.
```

### わざと失敗させる

`storage.tf` の `deletion_protection_enabled = var.protect_data` を、`= false` に変えて、もう一度 `terraform test` を実行します。

```text
  run "protected_settings"... fail
╷
│ Error: Test assertion failed
│ …
│ 守る環境では、表の削除保護を付けるはずです。
╵

Failure! 4 passed, 1 failed.
```

だれかがうっかり守りを外しても、`apply` の前に気づけます。確かめたら、**必ず元に戻し**、もう一度テストを通してください。

```bash
cd ../../../work
```

### 手元で確かめられること・られないこと

| 方法 | わかること | AWS につなぐか |
|---|---|---|
| `fmt -check` | 形がそろっているか | つながない |
| `validate` | 書き方・名前のまちがい | つながない |
| `test`（まねの provider） | **自分たちの決まり** を守っているか | つながない |
| `plan` | 本物が、どう変わるか | **読む** |
| `apply`（試し用の環境） | 本当に作れるか・動くか | **変える** |

下に行くほど確かですが、時間と手間がかかります。上から順に行います。

## 5. チームで使うとき：CI/CD

何人かで使うときは、自分の PC から `apply` するのをやめて、**CI/CD**（変更を自動で確かめて、配る仕組み）に任せます。

1. `.tf` を直して、**プルリクエスト** を出す
2. 自動で `fmt -check`・`validate`・`test`・`plan` が動き、**予定がプルリクエストに出る**
3. 別の人が、**コードと予定の両方** を読んで、承認する
4. 取りこまれたら、`apply` が自動で動く（本番は、もう一度承認）

- CI/CD には **アクセスキーを置かず**、OIDC（その場かぎりの身分証明）で IAM ロールを引き受けさせます。作り方は「[GitHub Actions で自動デプロイしよう](../../github-actions-cicd/README.md)」で学べます。
- `terraform plan -detailed-exitcode` は、変更がなければ `0`、エラーなら `1`、**変更があれば `2`** で終わります。毎朝動かして、`2` なら知らせる、という **ドリフトの見張り** に使えます。
- `plan` のログにも、構成や値が出ます。だれでも見られるリポジトリでは、とくに注意します。

---

## ✅ チェックリスト

- [ ] 手で変えた 512 MB を `plan` で見つけ、`apply` で 256 MB に戻した
- [ ] 新しく足されたものは、`plan` に出ないことを言える
- [ ] `terraform test` が 5 つとも `pass` した
- [ ] わざと失敗させた後、元に戻した
- [ ] Terraform は、失敗しても巻き戻らないことを言える

## 💡 考えてみよう

- 夜中の障害で、先輩がコンソールからメモリを増やして直しました。朝、あなたが別の変更を `apply` しようとしています。何に気をつけますか。
- `terraform test` が全部通れば、掲示板は必ず動くと言えるでしょうか。

<details>
<summary>解答例</summary>

- そのまま `apply` すると、**先輩の直しも元に戻り、障害がもう一度起きます**。`plan` に自分の変更と関係のない `~` がないかを読み、先輩に確かめて、先に `.tf` を本物に合わせます。
- 言えません。まねの provider は、本物の AWS の決まり（名前の重なり・権限・上限）を知りません。確かめられるのは、**設定に書いた決まり** だけです。本当に動くかは、試し用の環境に `apply` して確かめます。

</details>

## 📝 SAA 試験のポイント

- CloudFormation の **ドリフト検出** は、テンプレートと本物の違いを見つける。
- CloudFormation は、失敗すると既定で **ロールバック** する。
- **AWS Config** は設定の変化の記録と、決まりに合っているかの判定。**CloudTrail** は「だれが、いつ、何をしたか」の記録。
- CI/CD から AWS を使うときは、長期のキーではなく **IAM ロール（OIDC フェデレーション）**。

[← 07 モジュールと環境分け](07-modules.md) ｜ [目次](../README.md) ｜ [次へ：09 CDK と見比べよう →](09-cdk.md)
