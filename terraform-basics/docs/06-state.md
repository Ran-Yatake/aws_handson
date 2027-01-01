# 06 state：何が入っていて、どこに置くか

[← 05 安全な変更](05-safe-changes.md) ｜ [目次](../README.md) ｜ [次へ：07 モジュールと環境分け →](07-modules.md)

## この章のゴール

- state の中身を見て、**役割** を説明できる
- `sensitive` を付けても、**秘密の値が state に残る** ことを自分の目で見た
- state を **S3 のバケット** に引っ越した
- 2 つのターミナルで、**ロック** が働くのを見た
- state をなくしたり、壊したりしたときに、どうするかを言える

---

## 1. state の中を見る

`work/terraform.tfstate` を、エディターで開いてみましょう（**見るだけ** です。保存しないでください）。

```json
{
  "version": 4,
  "terraform_version": "1.17.3",
  "serial": 12,
  "lineage": "…",
  "outputs": { … },
  "resources": [
    {
      "mode": "managed",
      "type": "aws_dynamodb_table",
      "name": "notices",
      "instances": [
        {
          "attributes": {
            "arn": "arn:aws:dynamodb:ap-northeast-1:123456789012:table/hinata-practice-notices",
            …
```

| 項目 | 意味 |
|---|---|
| `serial` | 書きかわるたびに増える番号 |
| `lineage` | この state の「家系」の印。別の state で上書きするのを防ぐ |
| `resources` | アドレス（種類と名前）と、**本物の全部の属性** |

state の役割は、次の 3 つです。

1. **対応表**：設定の中の名前と、本物の ID を結ぶ
2. **順番の記録**：設定から消えたものも、正しい順番で消せるように、つながりを覚えておく
3. **値の置き場所**：ほかのリソースや出力が使う値を持つ

## 2. なぜ、秘密の値が入るのか

「本物の全部の属性」には、**パスワードも含まれます**。データベースを作るリソースにパスワードを渡せば、それも記録されます。Terraform は、次の `plan` で「変わったかどうか」を比べるために、前の値を覚えておくからです。

AWS を使わない練習で、確かめましょう。

```bash
cd ../labs/secret
terraform init
terraform apply
```

`main.tf` は、変数を 1 つ受け取って、`terraform_data`（Terraform に最初から入っている、何も作らない練習向きの部品）に覚えさせるだけです。変数には `sensitive = true`（秘密の値という印）が付いています。

```text
  # terraform_data.memo will be created
  + resource "terraform_data" "memo" {
      + id     = (known after apply)
      + input  = (sensitive value)
      + output = (known after apply)
    }
```

画面では **`(sensitive value)`** と隠れています。`yes` と答えて作ったら、state を開いてみます。

- PowerShell：`Select-String himawari terraform.tfstate`
- Mac / Linux：`grep himawari terraform.tfstate`

```text
            "input": {
              "value": "himawari",
```

**そのまま、読める文字で入っています**（表示の形は少し違うことがあります）。

![画面で隠れても、state には残る](../images/secrets.svg)

> [!CAUTION]
> `sensitive = true` は、**画面に出さない** だけです。暗号化ではありません。**state を読める人は、秘密の値も読めます**。だから、state は秘密のファイルとして扱い、**Git に入れません**。

### 秘密を state に入れない方法

| 方法 | 説明 |
|---|---|
| **AWS に作らせる** | RDS の `manage_master_user_password = true` のように、パスワードを AWS が作って Secrets Manager に入れる機能を使う。**いちばんおすすめ** |
| **`ephemeral`**（1.10 以上） | 実行の間だけ使い、state にも予定のファイルにも残さない値。変数に `ephemeral = true` と書く |
| **write-only 引数**（1.11 以上） | `value_wo` のように、名前が `_wo` で終わる引数。渡すだけで、記録しない。値を変えたいときは、`value_wo_version` の数字を増やす |
| **名前だけを渡す** | 秘密の値は Secrets Manager に手で入れ、Terraform では ARN だけを扱う。Lambda が、動くときに読む |

`ephemeral` を試します。`labs/secret/main.tf` の変数に、1 行足してください。

```hcl
  ephemeral   = true
```

```bash
terraform plan
```

```text
│ Error: Invalid use of ephemeral value
│ …
│ Ephemeral values are not valid for "input", because it is not a write-only
│ attribute and must be persisted to state.
```

（英文の細かい所は、版によって違います。）「この引数は state に残るので、`ephemeral` な値は使えません」と **断られました**。うっかり残すことを、仕組みで防いでくれるのです。足した行を消して、片付けます。

```bash
terraform destroy
cd ../../work
```

暗号化や Secrets Manager のくわしい話は、「[KMS と Secrets Manager の教材](../../kms-secrets-basics/README.md)」にあります。

## 3. 手元に置いておくと、何が困るか

- PC が壊れたら、**state もなくなる**
- 2 人で作業すると、**別々の state** を持ってしまう
- 同時に `apply` すると、**記録が壊れる**
- 秘密の値が、PC のフォルダに残る

そこで、みんなで使う場所に置きます。Terraform では、state の置き場所を **backend**（バックエンド）と呼びます。AWS では、**S3 のバケット** がよく使われます。

![state を S3 に置く](../images/remote-state.svg)

## 4. state のバケットを作る

ここで、「にわとりと卵」の問題があります。**state を置くバケットを、Terraform で作りたい。でも、その state はどこに置く？** この教材では、**そのバケットだけを作る小さな設定**（`terraform/bootstrap/`）を別に用意し、その state だけは手元に残します。

```bash
cd ../terraform/bootstrap
terraform init
terraform apply
```

中心の部分は、次のとおりです。

```hcl
# ① state 専用のバケット
resource "aws_s3_bucket" "state" {
  bucket_prefix = "hinata-tfstate-"
  force_destroy = var.allow_destroy
}

# ② バージョニング：壊れた state を、前の版に戻せるようにする
resource "aws_s3_bucket_versioning" "state" {
  bucket = aws_s3_bucket.state.id

  versioning_configuration {
    status = "Enabled"
  }
}
```

- ② の **バージョニング** が大切です。state を壊してしまっても、S3 の前の版に戻せます。
- S3 に置いたものは、何も指定しなくても、S3 が管理する鍵で **自動で暗号化** されます。もっと厳しくしたいときは、KMS の鍵を使います。

`3 to add` を確かめて `yes` と答えると、最後に名前が出ます。

```text
state_bucket_name = "hinata-tfstate-2027…"
```

教材のいちばん上にある `state.s3.tfbackend.example` を、**`state.s3.tfbackend`** という名前でコピーし、`bucket` を、いま出た名前に書きかえます。

```bash
cd ../..
cp state.s3.tfbackend.example state.s3.tfbackend
```

```hcl
bucket = "hinata-tfstate-2027…"
```

> [!NOTE]
> このファイルは `.gitignore` に入れてあります。バケットの名前は秘密ではありませんが、人によって違うので、共有しないほうが都合がよいからです。

## 5. work の state を、引っ越す

`work/backend.tf` を作ります。

```bash
cd work
```

```hcl
terraform {
  backend "s3" {
    key          = "practice/terraform.tfstate"
    region       = "ap-northeast-1"
    use_lockfile = true
  }
}
```

| 引数 | 意味 |
|---|---|
| `key` | バケットの中での、ファイルの場所。**環境ごとに必ず変える** |
| `use_lockfile = true` | S3 だけで **ロック** を行う（次の節） |
| （`bucket`） | ここには書かず、`init` のときに渡す |

> [!NOTE]
> `backend` の中では、**変数（`var.〇〇`）が使えません**。backend は、変数を読むよりも前に必要だからです。人や環境によって変わる値は、`-backend-config` で外から渡します。

引っ越します。**引数を `"` で囲む** のを忘れないでください（02 章の 7 節）。

```bash
terraform init -migrate-state "-backend-config=../state.s3.tfbackend"
```

```text
Initializing the backend...
Do you want to copy existing state to the new backend?
  Pre-existing state was found while migrating the previous "local" backend to the
  newly configured "s3" backend. …

  Enter a value: yes

Successfully configured the backend "s3"! Terraform will automatically
use this backend unless the backend configuration changes.
```

確かめます。

```bash
terraform state list
terraform plan
```

同じ一覧が出て、`plan` が **`No changes`** なら成功です。コンソールの **S3** でも、`hinata-tfstate-…` のバケットに `practice/terraform.tfstate` があることを見ておきましょう。

> [!IMPORTANT]
> 手元に、古い `terraform.tfstate` と `terraform.tfstate.backup` が残ります。もう使われませんが、**中身は秘密のファイルのまま** です。`No changes` を確かめたら、エクスプローラーなどで消してください。

## 6. ロックを見る

2 人が同時に `apply` すると、後から書いた人の記録だけが残り、state が壊れます。これを防ぐのが **ロック**（鍵をかけて、順番に使う仕組み）です。

ターミナルを **2 つ** 開き、どちらも `work/` に移動します。2 つ目でも、02 章のプロファイルの指定が必要な人は、もう一度行います。

**ターミナル A** で、`apply` を始めて、`Enter a value:` のところで **止めておきます**。予定がないと聞かれずに終わってしまうので、変数を 1 つ変えます。

```bash
terraform apply "-var=memory_size=512"
```

**ターミナル B** で、`plan` を実行します。

```bash
terraform plan
```

```text
│ Error: Error acquiring the state lock
│
│ Error message: operation error S3: PutObject, https response error
│ StatusCode: 412, … PreconditionFailed: At least one of the pre-conditions you
│ specified did not hold
│ Lock Info:
│   ID:        …
│   Path:      hinata-tfstate-2027…/practice/terraform.tfstate
│   Operation: OperationTypeApply
│   Who:       …
│   Created:   2027-…
```

B は止められました。**だれが（Who）・いつから（Created）** 使っているかも、わかります。コンソールの S3 を見ると、`practice/terraform.tfstate.tflock` というファイルがあるはずです。これがロックの正体です。

ターミナル A で **`no`** と入力して、やめます。`.tflock` が消え、B の `plan` も通るようになります。

### しくみ

ロックは、S3 の **条件付き書き込み**（その名前のファイルが **まだないときだけ** 書ける機能）を使っています。A が先に `.tflock` を作ったので、B の書き込みは `412`（条件に合わない）で断られました。

> [!IMPORTANT]
> 少し前の記事や本では、ロックのために **DynamoDB の表**（`dynamodb_table`）を作ります。執筆時点の公式ドキュメントでは、この方法は **非推奨** で、将来の版でなくなると書かれています。新しく作るなら、`use_lockfile = true` だけで足ります。なお、`use_lockfile` の **既定は `false`** です。書き忘れると、ロックなしで動いてしまいます。

### 鍵が残ってしまったとき

`apply` の途中で PC の電源が切れると、`.tflock` が残ることがあります。

1. `Who` と `Created` を見て、**本当にだれも作業していない** ことを、本人に確かめる
2. エラーに出た `ID` を使って、`terraform force-unlock <ID>` を実行する

> [!WARNING]
> 「じゃまだから」と、確かめずに外してはいけません。作業中の人がいたら、ロックの意味がなくなります。少し待てばよいだけなら、`terraform plan -lock-timeout=60s`（60 秒まで待つ）が使えます。

## 7. state を読み書きできる人を絞る

state のバケットは、ほかのバケットよりも大事です。公式のドキュメントでは、必要な権限は次のとおりです（ワークスペースを使わない場合）。

| 対象 | 必要な操作 |
|---|---|
| バケット | `s3:ListBucket` |
| `practice/terraform.tfstate` | `s3:GetObject`・`s3:PutObject` |
| `practice/terraform.tfstate.tflock` | `s3:GetObject`・`s3:PutObject`・`s3:DeleteObject` |

- 本番の state（`prod/…`）は、**本番を触ってよい人とロール** だけに許可します。`key` を環境ごとに分けておくと、この線が引けます。
- state の本体には、**`s3:DeleteObject` はいりません**。うっかり消すのを防げます。

## 8. state をなくした・壊したとき

| 困りごと | すること |
|---|---|
| state の中身がおかしくなった | S3 のバージョニングで、**前の版** に戻す |
| state を消してしまった | S3 で **削除マーカー** を消す（バージョニングがあるとき） |
| どうしても戻せない | 本物を `import` で 1 つずつ取りこむ。または、本物を手で消して作り直す |
| 本物を手で消してしまった | `plan` すると「ないので作る」予定になる。それでよければ `apply` |

> [!CAUTION]
> `terraform state rm`・`terraform state push` など、state を直接書きかえるコマンドもあります。まちがえると、すぐに影響が出ます。**まず 05 章の `moved`・`import`・`removed` でできないか** を考えてください。どうしても使うときは、先に `terraform state pull` で写しを取ります。写しにも秘密が入るので、終わったら消します。

---

## ✅ チェックリスト

- [ ] `labs/secret` の state に、合言葉がそのまま入っているのを見て、片付けた
- [ ] state のバケットを作り、`state.s3.tfbackend` に名前を書いた
- [ ] `init -migrate-state` の後、`plan` が `No changes` になった
- [ ] ロックのエラーを見て、A を `no` で終えた
- [ ] 手元の古い `terraform.tfstate` を消した（`work/` のものだけ。`terraform/bootstrap/` のものは **消さない**）

## 💡 考えてみよう

- CDK では、state のことを考えませんでした。CDK の「記録」と「ロック」は、だれがしてくれていたのでしょうか。
- `terraform/bootstrap/` の state は、手元にあります。なくしたら、どうなるでしょうか。

<details>
<summary>解答例</summary>

- **CloudFormation** です。スタックがリソースの一覧を AWS の中に持ち、更新中のスタックには、別の更新を受け付けません。その代わり、CloudFormation が対応していないものは扱えません。
- バケットの中身（ほかの state）は無事なので、掲示板の作業は続けられます。ただし、`terraform destroy` でバケットを消せなくなります。`import` で取りこみ直すか、最後に手で消します。本番では、このバケットを CloudFormation で作る、作った後に bootstrap の state もそのバケットへ移す、といった方法があります。

</details>

## 📝 SAA 試験のポイント

- **S3 のバージョニング** は、上書きや削除から、前の版を取り戻せる。
- S3 の新しいオブジェクトは、既定で **SSE-S3** で暗号化される。鍵の管理や記録が必要なら **SSE-KMS**。
- 秘密の値は **Secrets Manager**（自動のローテーションがある）か、パラメータストアの SecureString に置く。コードやテンプレートに書かない。
- RDS のマスターパスワードは、**Secrets Manager に管理させる** ことができる。
- 同時の書き込みを防ぐには、**条件付き書き込み** が使える（S3 にも DynamoDB にもある）。

[← 05 安全な変更](05-safe-changes.md) ｜ [目次](../README.md) ｜ [次へ：07 モジュールと環境分け →](07-modules.md)
