# 02 事前準備

[← 01 全体像](01-overview.md) ｜ [目次](../README.md) ｜ [次へ：03 最初の apply →](03-first-apply.md)

## この章のゴール

- 作業用のユーザーと MFA、**予算アラート** がある
- **期限つきの認証情報** で、`aws sts get-caller-identity` が動く（アクセスキーは作らない）
- **Terraform** が入り、`terraform version` で 1.15 以上が出る
- AWS を使わない練習で、**HCL の読み方** をひととおり見た
- 引数を `"` で囲む理由がわかった

---

> [!NOTE]
> すでに姉妹教材で、ルートユーザーの MFA・作業用のユーザー・予算アラートを済ませている人は、**3 から** 始めれば OK です。くわしい画面の手順は、入門編「[はじめての EC2 で Web サイトを公開しよう](../../ec2-web-hosting/docs/02-setup.md)」の 02 章にあります。

## 1. 必要なもの

| もの | 説明 |
|---|---|
| AWS アカウント | **自分専用の学習用アカウント**（講師の指示に従う） |
| **AWS CLI v2** | 2.32.0 以上（`aws login` を使うため） |
| **Terraform** | 1.15 以上（この章で入れる） |
| **Python 3.11 以上** | `tools/` のスクリプトに使う |
| **Node.js 22 以上** | 09 章（CDK と見比べる）だけで使う |
| **Visual Studio Code** | 拡張機能 **HashiCorp Terraform** を入れると、色分けと入力の候補が出る |
| ディスクの空き | **5 GB 以上** を目安に。AWS の provider は大きく、フォルダごとに入る |

> [!NOTE]
> コンソールの画面は、ときどき変わります。この教材のボタン名・メニュー名は **執筆時点の日本語の表示** です。名前が少し違うときは、近いものを探してください。

## 2. アカウントを守る（まだの人だけ）

1. **ルートユーザー**（アカウントを作ったときのメールアドレスのユーザー）に **MFA** を設定し、ふだんは使わないようにします。ルートユーザーのアクセスキーは作りません。
2. 作業用のユーザーを用意します。**IAM Identity Center のユーザー**（おすすめ）か、**IAM ユーザー** に、**AdministratorAccess** を付け、MFA を設定します。
3. **Billing and Cost Management** → **予算** → **予算を作成** → **テンプレートを使用 (シンプル)** → **月次コスト予算** で、**5** USD などの小さな金額と、自分のメールアドレスを入れて作ります。

> [!WARNING]
> **AdministratorAccess** は「ほぼ何でもできる」権限で、**学習用の簡略化** です。Terraform は、**あなたの権限で** AWS を操作します。まちがった設定を `apply` すると、あなたに消せるものは全部消せてしまいます。本番では、作る範囲に合わせて権限を絞り、人の PC ではなく CI/CD の専用ロールから `apply` します（08 章）。

> [!NOTE]
> 予算アラートは、使いすぎを **知らせる** しくみです。リソースは自動では止まりません。

## 3. AWS にサインインする（アクセスキーは使わない）

次のどちらかで、**期限つきの一時的な認証情報** を用意します。

**A. IAM Identity Center のユーザーの人**

```bash
aws configure sso
```

画面の指示に従い、開始 URL・リージョン（`ap-northeast-1`）・アカウント・許可セットを選びます。次の日からは `aws sso login` だけで済みます。

**B. IAM ユーザーなどで、コンソールにサインインしている人**

```bash
aws --version
aws login
```

`aws --version` が `2.32.0` より古いときは、[AWS CLI のインストール](https://docs.aws.amazon.com/ja_jp/cli/latest/userguide/getting-started-install.html) の手順で新しくします。リージョンを聞かれたら `ap-northeast-1` と答えます。認証情報は自動で更新され、**最長 12 時間** で切れます。

> [!TIP]
> **プロファイル名** を付けた人は、**次のコマンドの前に**、使うプロファイルを指定します。ターミナルを開くたびに必要です（例：`study` という名前のとき）。Terraform も、同じ指定を読みます。
>
> - PowerShell：`$env:AWS_PROFILE = "study"`
> - Mac / Linux：`export AWS_PROFILE=study`

確かめます。

```bash
aws sts get-caller-identity
aws configure set region ap-northeast-1
```

`Arn` が `...:root` で終わっていたら、**ルートユーザー** です。作業用のユーザーに切り替えてください。

> [!CAUTION]
> インターネットの記事には、次のように `.tf` にアクセスキーを書く例があります。**絶対にまねをしないでください**。
>
> ```hcl
> provider "aws" {
>   access_key = "..." # ✗ 書いてはいけない
>   secret_key = "..." # ✗ 書いてはいけない
> }
> ```
>
> `.tf` は、人に見せたり、Git に入れたりするファイルです。キーを書くと、そのまま漏れます。何も書かなければ、Terraform は AWS CLI と同じ場所の認証情報を使います。

## 4. Terraform を入れる

公式の [インストールのページ](https://developer.hashicorp.com/terraform/install) から入れます。

**Windows**

1. 上のページの **Windows** で、**AMD64**（ふつうの PC）の **Download** を押します。Arm の PC なら **ARM64** です。
2. zip を展開し、中の `terraform.exe` を、決めたフォルダ（例：`C:\tools\terraform`）に置きます。
3. スタートメニューで「環境変数」と入力し、**環境変数を編集** → 自分の **Path** → **編集** → **新規** で、そのフォルダを足します。
4. ターミナルを **開き直します**。

> [!TIP]
> Windows の **winget** が使える PC なら、`winget install --id Hashicorp.Terraform` でも入ります。これは公式のページには載っていない、winget のコミュニティが用意した方法です。学校の PC では、講師の指示に従ってください。

**Mac（Homebrew）**

```bash
brew tap hashicorp/tap
brew install hashicorp/tap/terraform
```

**Linux**：公式のページに、Ubuntu・RHEL などの手順があります。

確かめます。

```bash
terraform version
```

```text
Terraform v1.17.3
on windows_amd64
```

`v1.15` 以上なら OK です。

> [!NOTE]
> **なぜ 1.15 以上なのか**：06 章で、state を S3 に置きます。このとき `aws login` の認証情報を使えるのが、1.15 からです。IAM Identity Center の人も、教材とそろえるために 1.15 以上にしてください。

## 5. Python の準備

お知らせのデータを入れるスクリプトと、消し残りを調べるスクリプトに使います。**教材のいちばん上のフォルダ**（`terraform-basics`）で行います。

```bash
python -m venv .venv
```

- Windows (PowerShell)：`.\.venv\Scripts\Activate.ps1`
- Mac / Linux：`source .venv/bin/activate`

```bash
pip install -r tools/requirements.txt
python tools/notices.py --help
```

> [!NOTE]
> `boto3[crt]` の `[crt]` は、`aws login` の認証情報を読むための部品です。ないと、`aws login` の人のスクリプトは `MissingDependencyException` で止まります。

> [!TIP]
> PowerShell で「スクリプトの実行が無効」と出る場合は、`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` を実行してから、もう一度有効化してください。

## 6. HCL の読み方（AWS を使わない練習）

**HCL** は、Terraform の設定を書くための言葉です。プログラミング言語より、ずっと小さいものです。まず動かしてみましょう。

```bash
cd samples/hcl-basics
terraform init
terraform apply
```

`Enter a value:` と聞かれたら、`yes` と入力します（`y` だけでは進みません）。

```text
Apply complete! Resources: 0 added, 0 changed, 0 destroyed.

Outputs:

days = toset([
  "土",
  "日",
])
labels = {
  "entrance" = "1 階"
  "gym" = "3 階"
  "library" = "2 階"
}
memory = 256
name = "hinata-practice"
upstairs = [
  "gym",
  "library",
]
```

`Resources: 0 added` です。計算して、画面に出しただけです。`main.tf` を開いて、下の説明と見比べてください。

### ブロックと引数

HCL は、**ブロック** と **引数** の 2 つでできています。

```hcl
resource "aws_s3_bucket" "flyers" {
  bucket_prefix = "hinata-practice-flyers-"
  force_destroy = true
}
```

| 部分 | 名前 | 意味 |
|---|---|---|
| `resource` | ブロックの種類 | 「作って管理するもの」 |
| `"aws_s3_bucket"` | リソースの種類 | provider が決めた名前。変えられない |
| `"flyers"` | リソースの名前 | **自分で付ける、設定の中だけの名前**。AWS には出ない |
| `force_destroy = true` | 引数 | `名前 = 値` |

ほかの場所からは、**`aws_s3_bucket.flyers.id`**（種類.名前.属性）と書いて使います。この `aws_s3_bucket.flyers` を **アドレス**（住所）と呼びます。

### `samples/hcl-basics/main.tf` の読み方

| 番号 | 書き方 | 意味 |
|---|---|---|
| ① | `variable "environment" { … }` | 外から渡せる値。使うときは `var.environment` |
| ② | `locals { … }` | 中だけで使う値。使うときは `local.name`（`s` が付かない） |
| ③ | `"hinata-${var.environment}"` | 文字の中に値をはめ込む |
| ④ | `{ entrance = 1 }`・`["土", "日"]` | 名前と値の組（map）と、順番のある並び（list） |
| ⑤ | `[for room, floor in … : room if floor >= 2]` | 並びから、新しい並びを作る。map は **名前の順** に取り出される |
| ⑥ | `条件 ? A : B` | 条件が正しければ A、そうでなければ B |
| ⑦ | `output "name" { … }` | 最後に見せる値 |
| ⑧ | `toset(…)` | 「重複も順番もない集まり」（set）に直す。`for_each` でよく使う |

### 変数を渡してみる

```bash
terraform plan "-var=environment=prod"
```

`name` が `hinata-prod` に、`memory` が `512` に変わる予定が出ます。`plan` なので、何も変わりません。

値の渡し方は、いくつかあります。同じ変数を 2 か所で渡したときは、**下のほうが優先** です。

| 渡し方 | 使いどころ |
|---|---|
| `default` | いつもの値 |
| 環境変数 `TF_VAR_environment` | CI/CD など |
| `terraform.tfvars`・`〇〇.auto.tfvars`（ファイル） | 環境ごとの設定。自動で読まれる |
| `-var`・`-var-file`（コマンド） | 1 回だけ変えたいとき |

### 1 行だけ試す：console

```bash
terraform console
```

`> ` が出たら、式を入れて試せます。終わるときは `exit` です。

```text
> upper("hinata")
"HINATA"
> [for d in ["土", "日"] : "${d}曜日"]
[
  "土曜日",
  "日曜日",
]
> exit
```

終わったら、教材のいちばん上に戻ります。

```bash
cd ../..
```

## 7. 引数は `"` で囲む（Windows の人は必ず読む）

この教材では、`.` や `[` が入る引数を、いつも **`"` で囲みます**。Windows PowerShell は、`-` で始まる引数を `.` のところで 2 つに切ることがあるからです。

| 書いたもの | Terraform に届くもの |
|---|---|
| `-target=aws_s3_bucket.flyers` | `-target=aws_s3_bucket` と `.flyers` ✗ |
| `"-target=aws_s3_bucket.flyers"` | `-target=aws_s3_bucket.flyers` ○ |

もう 1 つ、05 章で出てくる `board["entrance"]` のようなアドレスを、`terraform state show` などのコマンドに渡すと、**引数の中に `"` が入ります**（この教材の手順では使いませんが、自分で調べるときに必要になります）。

| ターミナル | 書き方 |
|---|---|
| Windows PowerShell 5.1（青い画面） | `'aws_ssm_parameter.board[\"entrance\"]'` |
| PowerShell 7・Mac・Linux | `'aws_ssm_parameter.board["entrance"]'` |

どちらの PowerShell かは、`$PSVersionTable.PSVersion` でわかります。

> [!TIP]
> `init` をするフォルダごとに、AWS の provider（数百 MB 以上）が入ります。空き容量や回線が気になる人は、先に空のフォルダを作り、環境変数 `TF_PLUGIN_CACHE_DIR` でその場所を指定すると、provider を使い回せます。ただし、新しいフォルダでは、すでに `init` したフォルダの `.terraform.lock.hcl` を先にコピーしておかないと、使い回しが効きません。うまくいかないときは、この設定をやめれば元どおりです。

---

## ✅ チェックリスト

- [ ] 予算アラートがある
- [ ] `aws sts get-caller-identity` で、作業用のユーザーが表示された
- [ ] `terraform version` が 1.15 以上
- [ ] `samples/hcl-basics` を動かし、`-var` で `prod` の予定を見た
- [ ] `python tools/notices.py --help` が動いた

## 💡 考えてみよう

- `var.name` と `local.name` は、どう使い分けるとよいでしょうか。
- `.tf` に認証情報を書いていないのに、Terraform はどうやって「だれとして」AWS につなぐのでしょうか。

<details>
<summary>解答例</summary>

- **外から変えたいもの**（環境の名前・大きさ）は `variable`、**中で組み立てるもの**（`hinata-${var.environment}` など）は `locals` にします。何でも変数にすると、渡す側が迷います。
- AWS CLI と同じく、環境変数や `~/.aws` の設定から読みます。`aws login` や `aws configure sso` で用意した、期限つきの認証情報が使われます。

</details>

## 📝 SAA 試験のポイント

- 人のサインインは **IAM Identity Center**（一時的な認証情報）が推奨。長期の **アクセスキーは、なるべく作らない**。
- **ルートユーザー** は日常の作業に使わず、MFA を付ける。
- IaC の道具に渡す権限も **最小権限**。自動化には、ユーザーではなく **IAM ロール** を使う。
- **AWS Budgets** は、予算を超えそうなときに知らせる。

[← 01 全体像](01-overview.md) ｜ [目次](../README.md) ｜ [次へ：03 最初の apply →](03-first-apply.md)
