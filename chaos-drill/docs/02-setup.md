# 02 事前準備

[← 01 全体像](01-overview.md) ｜ [目次](../README.md) ｜ [次へ：03 インフラ構築 →](03-deploy-infra.md)

## この章のゴール

- 必要なツールがインストールされ、AWS CLI から **自分の学習用のアカウント** を操作できる
- 使いすぎを防ぐ **予算アラート** が設定されている
- `tools/` 用の **Python の仮想環境（venv）** ができている
- CDK の **ブートストラップ** が済んでいる

---

## 1. 必要なもの

| ツール | バージョンの目安 | 確認コマンド |
|---|---|---|
| AWS アカウント | **自分専用の学習用アカウント**（講師の指示に従う） | ― |
| AWS CLI | v2（新しいもの） | `aws --version` |
| Node.js | 22 以上（LTS 推奨） | `node --version` |
| Python | 3.11 以上 | `python --version`（Mac は `python3 --version`） |
| ブラウザ | Chrome・Edge・Firefox などの最新版 | ― |
| エディタ | VS Code など | ― |

> [!NOTE]
> **Docker は不要です**。アプリのコンテナイメージは、03 章の `cdk deploy` のときに、AWS の **CodeBuild** がビルドして ECR に置きます。

> [!CAUTION]
> この教材は、**本物の障害を起こす操作**（タスクを止める・CPU を使い切る・ネットワークを切る）をします。**本番の環境・会社や学校の共用のアカウント・他人と共有しているアカウントでは、絶対に実習しないでください**。講師から「1 人 1 つの学習用アカウント」が配られている場合は、それを使います。

## 2. 教材フォルダを用意する

講師から配布されたフォルダ（`chaos-drill`）を作業用の場所に置き、ターミナルで開きます。

```bash
cd chaos-drill
```

以降、コマンドは **このフォルダを起点に** 説明します。

## 3. AWS の認証情報を設定する

講師の指示に従って、AWS CLI に認証情報を設定してください。主な方法は次のとおりです。

- **IAM Identity Center (SSO) を使う場合**：`aws configure sso`
- **コンソールのサインイン情報を使う場合**：`aws login`
- **アクセスキーを使う場合**：`aws configure`

> [!CAUTION]
> アクセスキーは **パスワードと同じ** です。チャットや GitHub に貼り付けないでください。

設定できたら、次のコマンドで確認します。

```bash
aws sts get-caller-identity
```

`Account`（12 桁のアカウント ID）と `Arn` が表示されれば OK です。**表示されたアカウントが、自分の学習用のアカウントであること** を必ず確かめてください。

この教材は **東京リージョン（ap-northeast-1）** で動かします。

```bash
aws configure get region
aws configure set region ap-northeast-1
```

> [!NOTE]
> SSO やプロファイルを使っている場合は、以降のコマンドに `--profile 名前` を付けるか、環境変数 `AWS_PROFILE` を設定してください。`tools/` のスクリプトも `AWS_PROFILE` を読みます。

## 4. 予算アラートを設定する（必須）

この教材は **時間課金のリソース**（Fargate のタスク・ALB・パブリック IPv4 アドレス）を作り、**AWS FIS の実験は、動かした時間（分）ごとに** 費用がかかります。消し忘れに気づけるように、最初に **AWS Budgets** で予算アラートを作っておきましょう。

1. AWS マネジメントコンソールで **Billing and Cost Management** → **予算（Budgets）** を開きます。
2. **予算を作成** → **テンプレートを使用** → **月次コスト予算** を選びます。
3. 予算額を **10 USD** など小さめにし、通知先に自分のメールアドレスを入れて作成します。

> [!NOTE]
> 学校や組織のアカウントでは、この画面を開けない場合があります。その場合は講師に確認してください。

## 5. Python の仮想環境を用意する

学生の PC で動かすスクリプト（`tools/` フォルダ）用に、Python の **仮想環境（venv）** を作ります。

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

`tools/` のスクリプトは、Python の標準ライブラリと **boto3**（AWS SDK for Python）だけを使います。

| スクリプト | 何に使うか | 章 |
|---|---|---|
| `load.py` | お店にお客さんのアクセスを流し、お客さんから見た様子（成功・エラー・応答時間）を表示する | 04〜07 |
| `status.py` | タスク（AZ・ヘルスチェック）・アラーム・スイッチ・実験の様子をまとめて表示する | 04〜07 |
| `slo.py` | Application Signals の SLO を作る・見る・消す | 04・08 |
| `experiment.py` | AWS FIS の実験を始める・見る・止める | 05・07 |
| `switch.py` | わざと壊すスイッチ・改善モードを切り替える | 06・07 |
| `logs_query.py` | よく使う Logs Insights のクエリを実行する | 06 |
| `cleanup_ssm.py` | FIS 用の SSM の登録の消し残りを片付ける | 08 |

> [!TIP]
> PowerShell で「スクリプトの実行が無効」と表示される場合は、`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` を実行してから、もう一度有効化してください。
> この教材では、ターミナルを **2〜3 個** 同時に使います（アクセスを流し続ける・様子を見る・操作する）。新しく開いたターミナルでは、`tools` フォルダで **毎回 venv を有効化** してください。

## 6. CDK の依存パッケージをインストールする

教材フォルダに戻り、`infra` フォルダに移動します。

```bash
cd ../infra
npm install
```

インストールが終わったら、CDK が動くことを確認します。

```bash
npx cdk --version
```

## 7. CDK のブートストラップ

CDK は、デプロイに使うファイル（アプリのソースの zip や Lambda のコードなど）を置く S3 バケットや IAM ロールを、事前に作っておく必要があります。これを **ブートストラップ** と呼びます。アカウントとリージョンごとに 1 回だけ必要です。

```bash
npx cdk bootstrap
```

次のように表示されれば成功です（`xxxxxxxxxxxx` の部分は自分のアカウント ID）。

```text
 ✅  Environment aws://xxxxxxxxxxxx/ap-northeast-1 bootstrapped.
```

すでに実行済みの場合は「no changes」と表示されますが、問題ありません。

## 8. 通知のメールアドレスを決める（任意）

アラームが鳴ったときに、メールで知らせることができます（03 章の ⑩）。受け取りたい場合は、`infra/cdk.json` の `notifyEmail` に **自分のメールアドレス** を入れておきます。

```json
"notifyEmail": "you@example.com",
```

空のままでも実習はできます（アラームの状態は、コンソールと `status.py` で見られます）。

---

## ✅ チェックリスト

- [ ] `aws sts get-caller-identity` で **自分の学習用のアカウント** が表示された
- [ ] リージョンが `ap-northeast-1` になっている
- [ ] 予算アラートを設定した
- [ ] `tools/.venv` を作り、`pip install` が成功した
- [ ] `npx cdk bootstrap` が成功した

## 💡 考えてみよう

- この教材では、学生の PC に Docker がなくても、コンテナイメージを作れます。だれが、どこで `docker build` をしているのでしょうか。
- 障害の実験を、本番と同じ構成の「共用の検証環境」でするとしたら、事前にだれに・何を伝えておくべきでしょうか。

<details>
<summary>解答例</summary>

- `cdk deploy` のときに、CDK が `app/` フォルダを zip にして S3 に置き、**CodeBuild のプロジェクト**（`chaos-drill-image`）がそれを取り出して、AWS の中で `docker build` と ECR への `docker push` をしています（03 章の ④）。CDK のカスタムリソースが、ビルドが終わるまで待ってから ECS のサービスを作ります。
- その環境を使っている **ほかのチーム全員** に、**いつ（日時・長さ）・何を（どんな障害を・どの範囲に）・なぜ** 行うか、**止める条件と連絡先** を事前に伝えます。実験中にアラームが鳴っても「訓練だ」とわかるようにするためと、ほかの人の作業（テストやデモ）を壊さないためです。本番で行う場合は、さらに責任者の承認や、お客さんへの影響の見積もりが必要です。

</details>

[← 01 全体像](01-overview.md) ｜ [目次](../README.md) ｜ [次へ：03 インフラ構築 →](03-deploy-infra.md)
