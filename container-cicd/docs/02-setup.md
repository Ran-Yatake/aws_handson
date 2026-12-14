# 02 事前準備

[← 01 全体像](01-overview.md) ｜ [目次](../README.md) ｜ [次へ：03 インフラ構築 →](03-deploy-infra.md)

## この章のゴール

- 必要なツール（**git** を含む）がインストールされている
- AWS CLI から自分の AWS アカウントを操作できる
- 使いすぎを防ぐ **予算アラート** が設定されている
- `tools/` のスクリプト用の Python の仮想環境と、**git-remote-codecommit** が入っている
- CDK のブートストラップが済んでいる

---

## 1. 必要なもの

| ツール | バージョンの目安 | 確認コマンド |
|---|---|---|
| AWS アカウント | 講師の指示に従う | ― |
| AWS CLI | v2（新しいもの） | `aws --version` |
| Node.js | 22 以上（LTS 推奨） | `node --version` |
| Python | 3.11 以上 | `python --version`（Mac は `python3 --version`） |
| **git** | 2.x | `git --version` |
| ブラウザ | Chrome / Edge / Safari など | ― |
| エディタ | VS Code など | ― |
| Docker（**任意**） | Docker Desktop など | `docker --version` |

インストールされていないものは、各公式サイトからインストールしてください。

> [!NOTE]
> **Docker は必須ではありません**。この教材では、コンテナイメージのビルドを **AWS CodeBuild**（AWS 上のビルド環境）が行います。学生の PC で `docker build` をしなくても、最後まで進められます。
> Docker がある人は、04 章で **任意** で、自分の PC でイメージを作って動かしてみることができます。

> [!TIP]
> Mac では `python` ではなく `python3` と打つ場合があります。この教材の `python` は、自分の環境に合わせて読み替えてください。

## 2. 教材フォルダを用意する

講師から配布されたフォルダ（`container-cicd`）を作業用の場所に置き、ターミナルで開きます。

```bash
cd container-cicd
```

以降、コマンドは **このフォルダを起点に** 説明します。

## 3. AWS の認証情報を設定する

講師の指示に従って、AWS CLI に認証情報を設定してください。主な方法は次のとおりです。

- **IAM Identity Center (SSO) を使う場合**：`aws configure sso`
- **コンソールのサインイン情報を使う場合**：`aws login`
- **アクセスキーを使う場合**：`aws configure`

> [!CAUTION]
> アクセスキーは **パスワードと同じ** です。チャットや GitHub に貼り付けないでください。この教材では、git の認証にも **AWS の認証情報** を使うので、Git 用のパスワードを別に作る必要はありません（6 節）。

設定できたら、次のコマンドで確認します。

```bash
aws sts get-caller-identity
```

`Account`（12 桁のアカウント ID）と `Arn` が表示されれば OK です。

この教材は **東京リージョン (ap-northeast-1)** で動かします。

```bash
aws configure get region
aws configure set region ap-northeast-1
```

> [!NOTE]
> SSO やプロファイルを使っている場合は、以降のコマンドに `--profile 名前` を付けるか、環境変数 `AWS_PROFILE` を設定してください。`tools/` のスクリプトと、git（git-remote-codecommit）も `AWS_PROFILE` を読みます。

## 4. 予算アラートを設定する（必須）

この教材は **時間課金のリソース**（ALB・Fargate・ElastiCache など）を作ります。消し忘れに気づけるように、最初に **AWS Budgets** で予算アラートを作っておきましょう。

1. AWS マネジメントコンソールで **Billing and Cost Management** → **予算 (Budgets)** を開きます。
2. **予算を作成** → **テンプレートを使用** → **月次コスト予算** を選びます。
3. 予算額を **10 USD** など小さめにし、通知先に自分のメールアドレスを入れて作成します。

> [!NOTE]
> 学校や組織のアカウントでは、この画面を開けない場合があります。その場合は講師に確認してください。

## 5. Python の仮想環境を用意する

学生の PC で動かすスクリプト（`tools/` フォルダ）用に、Python の **仮想環境 (venv)** を作ります。

```bash
cd tools
python -m venv .venv
```

仮想環境を **有効化** します（OS によってコマンドが違います）。

**Windows (PowerShell)**

```powershell
.\.venv\Scripts\Activate.ps1
```

**Mac / Linux**

```bash
source .venv/bin/activate
```

プロンプトの先頭に `(.venv)` と表示されたら、パッケージをインストールします。

```bash
pip install -r requirements.txt
```

| パッケージ | 何に使うか |
|---|---|
| `boto3` | AWS SDK for Python。スタックの出力・デプロイの様子・注文のテーブルを読むのに使う |
| `git-remote-codecommit` | git が **AWS の認証情報で** CodeCommit に clone / push できるようにする（6 節） |

> [!TIP]
> PowerShell で「スクリプトの実行が無効」と表示される場合は、`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` を実行してから、もう一度有効化してください。
> ターミナルを新しく開いたときは、`tools` フォルダで **毎回 venv を有効化** してください。git で CodeCommit を使うとき（05・06 章）も、**venv を有効にしたターミナル** で操作します。

## 6. git と CodeCommit の準備

この教材のアプリのソースは、**AWS CodeCommit**（AWS の Git リポジトリ）に置きます。リポジトリは 03 章の `cdk deploy` で、`app/` フォルダの中身を最初のコミットとして入れた状態で作られます。

CodeCommit への接続には、いくつかの方法があります。

| 方法 | 認証 | この教材 |
|---|---|---|
| HTTPS + Git 認証情報 | IAM ユーザーに Git 用のユーザー名・パスワードを作る | 使わない（SSO では使えない） |
| SSH | IAM ユーザーに SSH の公開鍵を登録する | 使わない |
| **HTTPS（GRC）= git-remote-codecommit** | **AWS CLI と同じ認証情報**（SSO・`aws login`・アクセスキー） | **使う** |

5 節でインストールした `git-remote-codecommit` が入っていると、git は `codecommit::ap-northeast-1://リポジトリ名` という形の URL を理解できるようになります。確認しておきましょう（venv を有効にしたターミナルで）。

```bash
pip show git-remote-codecommit
```

`Name: git-remote-codecommit` と `Version:` が表示されれば OK です。「見つからない（not found）」と表示された場合は、venv が有効になっているか確認してください。git は、venv の中にある `git-remote-codecommit` のコマンドを自動で呼び出します。

git を初めて使う場合は、コミットに記録される名前とメールアドレスを設定します（このパソコンで 1 回だけ）。

```bash
git config --global user.name "自分の名前"
git config --global user.email "自分のメールアドレス"
```

> [!NOTE]
> CodeCommit は、2024 年 7 月に新しいお客様の受け付けを止めていましたが、**2025 年 11 月に一般提供に戻り**、新しいアカウントでもリポジトリを作れるようになりました。GitHub のリポジトリから動かす方法（AWS CodeConnections）は、09 章の課題 1 で扱います。

## 7. CDK の依存パッケージをインストールする

教材フォルダに戻り、`infra` フォルダに移動します。

```bash
cd ../infra
npm install
```

インストールが終わったら、CDK が動くことを確認します。

```bash
npx cdk --version
```

## 8. CDK のブートストラップ

CDK は、デプロイに使うファイル（Lambda のコードや、CodeCommit に最初に入れるアプリのコードの zip など）を置く S3 バケットや IAM ロールを、事前に作っておく必要があります。これを **ブートストラップ** と呼びます。アカウントとリージョンごとに 1 回だけ必要です。

```bash
npx cdk bootstrap
```

次のように表示されれば成功です（数字は自分のアカウント ID）。

```text
 ✅  Environment aws://xxxxxxxxxxxx/ap-northeast-1 bootstrapped.
```

すでに実行済みの場合は「no changes」と表示されますが、問題ありません。

---

## ✅ チェックリスト

- [ ] `aws sts get-caller-identity` で自分のアカウントが表示された
- [ ] リージョンが `ap-northeast-1` になっている
- [ ] 予算アラートを設定した
- [ ] `git --version` で git が表示された（名前とメールアドレスも設定した）
- [ ] `tools/.venv` を作り、`pip install` が成功した（`git-remote-codecommit` も入った）
- [ ] `npx cdk bootstrap` が成功した

## 💡 考えてみよう

- この教材では、学生の PC に Docker がなくても、コンテナイメージを作れます。だれが、どこで `docker build` をしているのでしょうか？
- git の認証に、Git 専用のパスワードではなく AWS の認証情報（git-remote-codecommit）を使うと、どんな良い点があるでしょうか？

<details>
<summary>解答例</summary>

- **AWS CodeBuild** が、AWS 上に用意したビルド用のコンピューター（コンテナ）の中で `docker build` をしています（`app/buildspec.yml`）。学生の PC がするのは `git push` だけです。チームの全員が同じ環境でビルドするので、「自分の PC の Docker の版が違ってビルドできない」といった問題も起きにくくなります。
- 覚えるパスワードや鍵が増えません。SSO の一時的な認証情報もそのまま使え、時間がたつと自動で無効になります。だれが push したかは IAM の利用者として CloudTrail に残ります。IAM のポリシーで「このリポジトリには push できない」などの権限も、ほかの AWS の操作と同じ方法で管理できます。

</details>

[← 01 全体像](01-overview.md) ｜ [目次](../README.md) ｜ [次へ：03 インフラ構築 →](03-deploy-infra.md)
