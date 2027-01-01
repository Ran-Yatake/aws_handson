# 05 安全な変更：count の落とし穴と、moved・import・removed

[← 04 掲示板を作る](04-notice-board.md) ｜ [目次](../README.md) ｜ [次へ：06 state →](06-state.md)

## この章のゴール

- `plan` の記号を読み、**本物が消える予定** に気づける
- `count` で作った並びから 1 つ外すと、**関係のないものまで作り直される** 予定を見た
- `moved` で、本物を変えずに `for_each` へ引っ越した
- 手作業で作ったものを `import` で取りこみ、`removed` で手放した
- データを守る設定と、その **限界** を言える

---

> [!CAUTION]
> この章の前半（1〜3 節）は、`work/` で **plan だけ** を見ます。`apply` はしません。後半は、練習専用の `labs/refactor/` で行います。

## 1. 記号の読み方

![plan の記号の読み方](../images/plan-symbols.svg)

`plan` が長くて読みきれないときは、次の順番で見ます。

1. 最後の行の **`to destroy`** が 0 か
2. 0 でなければ、`-` と `-/+` の付いた **`#` の行** を全部読む
3. それが **データを持つもの**（表・バケット・データベース）なら、手を止める

> [!IMPORTANT]
> 作り直し（`-/+`）は、最後の行では **`1 to add … 1 to destroy`** と数えられます。「足して引いて 0 だから同じ」ではありません。**中のデータは引っ越しません**。

## 2. 作り直しになる変更を、予定だけ見る

`work/` で、`storage.tf` の表のキーの名前を、2 か所（`hash_key` と `attribute` の `name`）とも `noticeId` から `id` に変えて保存します。

```bash
terraform plan
```

```text
  # aws_dynamodb_table.notices must be replaced
-/+ resource "aws_dynamodb_table" "notices" {
      ~ arn      = "arn:aws:dynamodb:ap-northeast-1:123456789012:table/hinata-practice-notices" -> (known after apply)
      ~ hash_key = "noticeId" -> "id" # forces replacement
        name     = "hinata-practice-notices"
        …
    }
```

見るところは 2 つです。

- **`must be replaced`**：作り直し
- **`# forces replacement`**：その原因になった引数

DynamoDB のキーは、後から変えられません。だから、表を消して作り直すしかなく、中のお知らせは消えます。同じ変更でも、メモリの大きさなら `~`（その場で変える）で済みます。**どの引数が作り直しになるか** は、provider のドキュメントに `Forces new resource` と書いてあります。

**2 か所とも `noticeId` に戻し**、`terraform plan` が `No changes` になることを確かめてください。

> [!NOTE]
> **CloudFormation との違い**：CloudFormation の置き換えは「**作ってから、消す**」順番です。Terraform の既定は「**消してから、作る**」（`-/+`）です。名前がぶつからない代わりに、**止まる時間** ができます。リソースに次のように書くと、CloudFormation と同じ順番（`+/-`）になります。ただし、名前を固定しているものは、新旧が同時に存在できないので、失敗します。
>
> ```hcl
>   lifecycle {
>     create_before_destroy = true
>   }
> ```

## 3. 見た予定を、そのまま実行する

`plan` を見てから `apply` するまでの間に、だれかが別の変更をすると、**見た予定と違うこと** が起きるかもしれません。予定をファイルに保存しておけば、その予定だけを実行できます。

```bash
terraform plan -out=tfplan
terraform show tfplan
terraform apply tfplan
```

- `terraform apply tfplan` は、**確認を聞きません**。もう見た予定だからです。
- 予定を作った後に state が変わっていたら、`Saved plan is stale`（予定が古い）というエラーで止まります。

> [!CAUTION]
> 予定のファイルには、変数の値や設定が **全部入っています**。秘密の値も入ることがあるので、state と同じように扱い、Git に入れません。この教材の `.gitignore` には、`tfplan` を入れてあります。

## 4. count の落とし穴

ここからは、練習用のフォルダです。

```bash
cd ../labs/refactor
terraform init
```

`main.tf` は、掲示板の置き場所ごとに、**SSM パラメータ**（設定の値を置く、無料の小さな入れ物）を 1 つ作ります。

```hcl
locals {
  boards = ["entrance", "library", "gym"]
}

# ★ 掲示板の置き場所ごとに、パラメータを 1 つ作る（count を使った、よくない例）
resource "aws_ssm_parameter" "board" {
  count = length(local.boards)

  name  = "/hinata-lab/boards/${local.boards[count.index]}"
  type  = "String"
  value = "ready"
}
```

`count` は、「この数だけ作る」という書き方です。`count.index` は 0 から始まる番号です。`apply` します。

```bash
terraform apply
terraform state list
```

```text
aws_ssm_parameter.board[0]
aws_ssm_parameter.board[1]
aws_ssm_parameter.board[2]
```

**番号** で覚えられています。ここで、玄関（entrance）の掲示板をやめることになりました。一覧から外します。

```hcl
  boards = ["library", "gym"]
```

**`plan` だけ** を見ます。

```bash
terraform plan
```

```text
  # aws_ssm_parameter.board[0] must be replaced
-/+ resource "aws_ssm_parameter" "board" {
      ~ name = "/hinata-lab/boards/entrance" -> "/hinata-lab/boards/library" # forces replacement
      …

  # aws_ssm_parameter.board[1] must be replaced
-/+ resource "aws_ssm_parameter" "board" {
      ~ name = "/hinata-lab/boards/library" -> "/hinata-lab/boards/gym" # forces replacement
      …

  # aws_ssm_parameter.board[2] will be destroyed
  # (because index [2] is out of range for count)
  …

Plan: 2 to add, 0 to change, 3 to destroy.
```

玄関を 1 つやめるだけのつもりが、**3 つとも消えて、2 つ作り直し** です。

![count の落とし穴](../images/count-trap.svg)

`library` は 1 番から 0 番に、`gym` は 2 番から 1 番に、**番号がずれた** からです。これが表やサーバーだったら、残すはずのデータまで消えています。

> [!WARNING]
> この予定は `apply` しないでください。作り直しどうしで名前がぶつかり、「もうある」というエラーで途中で止まることもあります。

`boards` を元の 3 つに戻し、`terraform plan` が `No changes` になることを確かめます。

## 5. for_each に直し、moved で引っ越す

**名前** で覚える `for_each` に直します。`main.tf` の `resource` を、次のように書きかえます。

```hcl
resource "aws_ssm_parameter" "board" {
  for_each = toset(local.boards)

  name  = "/hinata-lab/boards/${each.value}"
  type  = "String"
  value = "ready"
}
```

`plan` を見ます。

```bash
terraform plan
```

```text
Plan: 3 to add, 0 to change, 3 to destroy.
```

作るものは何も変わらないのに、全部作り直しです。Terraform から見ると、`board[0]` がなくなって、`board["entrance"]` という **別のもの** が増えたからです。「これは同じものの引っ越しです」と教えるのが、**`moved` ブロック** です。`main.tf` の最後に足します。

```hcl
moved {
  from = aws_ssm_parameter.board[0]
  to   = aws_ssm_parameter.board["entrance"]
}

moved {
  from = aws_ssm_parameter.board[1]
  to   = aws_ssm_parameter.board["library"]
}

moved {
  from = aws_ssm_parameter.board[2]
  to   = aws_ssm_parameter.board["gym"]
}
```

```bash
terraform plan
```

```text
  # aws_ssm_parameter.board[0] has moved to aws_ssm_parameter.board["entrance"]
  # aws_ssm_parameter.board[1] has moved to aws_ssm_parameter.board["library"]
  # aws_ssm_parameter.board[2] has moved to aws_ssm_parameter.board["gym"]

Plan: 0 to add, 0 to change, 0 to destroy.
```

**0・0・0** になりました。`terraform apply` で、引っ越しを state に記録します。本物には、何も起きません。

では、もう一度、玄関を外します。

```hcl
  boards = ["library", "gym"]
```

```bash
terraform plan
```

```text
  # aws_ssm_parameter.board["entrance"] will be destroyed
  # (because key ["entrance"] is not in for_each map)
  …

Plan: 0 to add, 0 to change, 1 to destroy.
```

今度は **1 つだけ** です。これは思ったとおりなので、`terraform apply` します。

| | `count` | `for_each` |
|---|---|---|
| 覚え方 | 番号 `[0]` | 名前 `["entrance"]` |
| 途中を外すと | 後ろが全部ずれる | それだけが消える |
| 向いている使い方 | 「作るか、作らないか」（`count = var.enabled ? 1 : 0`） | 一覧から、いくつも作る |

> [!TIP]
> リソースの **名前を変えたとき**（`aws_dynamodb_table.notices` → `aws_dynamodb_table.board_notices`）も、同じことが起きます。CDK で「論理 ID が変わると作り直し」になるのと、同じ落とし穴です。Terraform では `moved` を 1 つ書けば防げます。

> [!NOTE]
> `moved` は、**全部の環境で `apply` が終わるまで** 消してはいけません。まだ引っ越していない環境では、`moved` がないと、作り直しになるからです。

## 6. import：手作業で作ったものを取りこむ

センターの前の担当者が、開館時間のパラメータを手作業で作っていたことにします。ターミナルから作ります。

```bash
aws ssm put-parameter --name /hinata-lab/opening-hours --type String --value "9:00-21:00" --region ap-northeast-1
```

> [!NOTE]
> Windows の **Git Bash** を使っている人は、`/hinata-lab/…` が `C:/…` のようなパスに変えられてしまいます。この 1 行だけは、PowerShell で実行してください。

Terraform は、これを知りません。`main.tf` の最後に、**`resource`**（こうなっているはずの形）と **`import`**（本物との結び付け）を足します。

```hcl
resource "aws_ssm_parameter" "opening_hours" {
  name  = "/hinata-lab/opening-hours"
  type  = "String"
  value = "9:00-21:00"
}

import {
  to = aws_ssm_parameter.opening_hours
  id = "/hinata-lab/opening-hours"
}
```

`id` に何を書くかは、リソースの種類ごとに違います。provider のドキュメントの、いちばん下の **Import** の節に書いてあります。

```bash
terraform plan
```

```text
  # aws_ssm_parameter.opening_hours will be imported
    resource "aws_ssm_parameter" "opening_hours" {
        name  = "/hinata-lab/opening-hours"
        type  = "String"
        value = (sensitive value)
        …
    }

Plan: 1 to import, 0 to add, 0 to change, 0 to destroy.
```

**`0 to change, 0 to destroy`** なら、書いた形と本物が合っています。もし `change` が出たら、**本物に合わせて `.tf` を直して** から、もう一度 `plan` を見ます。合ったら `apply` します。

> [!TIP]
> 本物の設定がよくわからないときは、`resource` を書かずに `import` だけを書き、`terraform plan "-generate-config-out=generated.tf"` を実行すると、本物から `.tf` を作ってくれます。ただし、いらない引数や、そのままでは使えない組み合わせが入ることがあります。**下書き** と考えて、必ず整理してください。

> [!NOTE]
> `terraform import` という昔からのコマンドもあります。ブロックのほうは、**`plan` で先に見られて、変更の記録がコードに残る** ので、いまはこちらがおすすめです。`import` ブロックは、`apply` が終わったら消してかまいません。

## 7. removed：本物を残して、手放す

開館時間のパラメータは、別のチームが管理することになりました。`.tf` からブロックを消すだけだと、**本物も消えます**。

`main.tf` から、`opening_hours` の `resource` と `import` の 2 つを消し、代わりに次を書きます。

```hcl
removed {
  from = aws_ssm_parameter.opening_hours

  lifecycle {
    destroy = false
  }
}
```

```bash
terraform plan
```

```text
  # aws_ssm_parameter.opening_hours will no longer be managed by Terraform, but will not be destroyed
  # (destroy = false is set in the configuration)
  …

Plan: 0 to add, 0 to change, 0 to destroy.
```

`will no longer be managed … but will not be destroyed`（もう管理しないが、消さない）と出ました。「Terraform の管理から外れるものがある」という警告も出ますが、そのとおりなので、`apply` します。

> [!WARNING]
> `destroy` を書き忘れると、既定は `true`、つまり **本物も消えます**。`plan` で `will not be destroyed` の文字を、必ず確かめてください。

![本物を変えずに state を直す 3 つのブロック](../images/state-blocks.svg)

## 8. 練習用を片付ける

`opening-hours` は、もう Terraform の管理の外です。`destroy` では消えないので、自分で消します（Git Bash の人は、ここも PowerShell で）。

```bash
terraform destroy
aws ssm delete-parameter --name /hinata-lab/opening-hours --region ap-northeast-1
```

`destroy` の予定は `2 to destroy`（library と gym）です。**手放したものは、自分で覚えておかなければならない** ことを、体で覚えてください。

`labs/refactor/main.tf` は、このままでかまいません。`work/` に戻ります。

```bash
cd ../../work
```

## 9. データを守る設定と、その限界

| 守り方 | 何から守るか | 守れないもの |
|---|---|---|
| `lifecycle { prevent_destroy = true }` | `plan` に削除が入ったら、**エラーで止める** | **ブロックごと消した場合**（守りの設定も一緒に消えるため）、コンソールからの削除 |
| `lifecycle { destroy = false }`（1.16 以上） | 消す予定のとき、本物を残して state から外す | コンソールからの削除。残ったものの管理 |
| **AWS 側の削除保護**（表の `deletion_protection_enabled` など） | **だれが、どの道具で** 消そうとしても止める | 先に保護を外された場合 |
| `force_destroy = false`（S3） | 中身のあるバケットの削除 | 先に空にされた場合 |
| バックアップ（ポイントインタイムリカバリなど） | 上の全部が失敗したとき | 取っていない期間 |

> [!IMPORTANT]
> いちばん頼りになるのは、**AWS 側の削除保護とバックアップ** です。Terraform の中の守りは、Terraform を使った事故しか防げません。07 章の本番用では、この 2 つを使います。

---

## ✅ チェックリスト

- [ ] `forces replacement` を見つけて、元に戻した（`work/` は `No changes`）
- [ ] `count` の予定（2 to add, 3 to destroy）を見て、`apply` しなかった
- [ ] `moved` で、0・0・0 になった
- [ ] `import` で `1 to import` を見て、`removed` で手放した
- [ ] `labs/refactor` を `destroy` し、`opening-hours` も消した

## 💡 考えてみよう

- `boards` の **最後** の `gym` を外した場合、`count` のままなら、予定はどうなったでしょうか。だから安全だと言えるでしょうか。
- 同僚が、表の `resource` の名前を直したプルリクエストを出しました。予定は `1 to add, 0 to change, 1 to destroy` です。何と返事をしますか。

<details>
<summary>解答例</summary>

- `1 to destroy` だけで、ほかは変わりません。番号がずれないからです。でも、**いつも最後から外すとは限りません**。「たまたま安全」に頼らず、最初から `for_each` にします。
- 「表が作り直しになり、データが消えます。`moved` ブロックを足して、0・0・0 になることを確かめてから、もう一度見せてください」と返事をします。

</details>

## 📝 SAA 試験のポイント

- CloudFormation の更新にも「中断なし・一時的な中断・**置き換え**」がある。置き換えでは、中のデータは移らない。
- CloudFormation で、手作業で作ったものを取りこむ機能は **リソースのインポート**。
- 本物を残して管理から外すには、**DeletionPolicy: Retain** を付けてから、テンプレートから消す。
- **DynamoDB の削除保護**・**RDS の削除保護** は、道具に関係なく、うっかり削除を止める。
- **Systems Manager パラメータストア** の標準パラメータは、追加料金なしで設定の値を置ける。

[← 04 掲示板を作る](04-notice-board.md) ｜ [目次](../README.md) ｜ [次へ：06 state →](06-state.md)
