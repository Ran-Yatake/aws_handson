# 02 事前準備

[← 01 全体像](01-overview.md) ｜ [目次](../README.md) ｜ [次へ：03 インフラ構築 →](03-deploy-infra.md)

## この章のゴール

- 必要なツールがインストールされている
- AWS CLI から自分の AWS アカウントを操作できる
- 使いすぎを防ぐ **予算アラート** が設定されている
- SageMaker の **クォータ（上限）** を確認できている

---

## 1. 必要なもの

| ツール | バージョンの目安 | 確認コマンド |
|---|---|---|
| AWS アカウント | 講師の指示に従う | ― |
| AWS CLI | v2 | `aws --version` |
| Node.js | 22 以上（LTS 推奨） | `node --version` |
| Python | 3.11 以上 | `python --version`（Mac は `python3 --version`） |
| Web ブラウザ | Chrome / Edge / Firefox / Safari の最新版 | ― |
| Git（任意） | 最新 | `git --version` |
| エディタ | VS Code など | ― |

インストールされていないものは、各公式サイトからインストールしてください。

> [!TIP]
> Mac では `python` ではなく `python3` と打つ場合があります。この教材の `python` は、自分の環境に合わせて読み替えてください。

## 2. 教材フォルダを用意する

講師から配布されたフォルダ（`factory-digital-twin`）を作業用の場所に置き、ターミナルで開きます。

```bash
cd factory-digital-twin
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

`Account`（12 桁のアカウント ID）と `Arn` が表示されれば OK です。

リージョンも確認しておきます。この教材は **東京リージョン (ap-northeast-1)** を想定しています。

```bash
aws configure get region
```

何も表示されない場合や別のリージョンの場合は、設定しておきます。

```bash
aws configure set region ap-northeast-1
```

> [!NOTE]
> SSO やプロファイルを使っている場合は、以降のコマンドに `--profile 名前` を付けるか、環境変数 `AWS_PROFILE` を設定してください。Python のスクリプトも、環境変数 `AWS_PROFILE` を見て同じ認証情報を使います。

## 4. 予算アラートを設定する（強く推奨）

使いすぎを防ぐため、最初に **AWS Budgets** で予算アラートを作っておきましょう。

1. AWS マネジメントコンソールで **Billing and Cost Management** → **予算 (Budgets)** を開きます。
2. **予算を作成** → **テンプレートを使用** → **月次コスト予算** を選びます。
3. 予算額を **5 USD** など小さめにし、通知先に自分のメールアドレスを入れて作成します。

> [!NOTE]
> 学校や組織のアカウントでは、この画面を開けない場合があります。その場合は講師に確認してください。

## 5. SageMaker のクォータを確認する

AWS には、使いすぎや事故を防ぐための **クォータ（上限）** があります。新しいアカウントでは、SageMaker の学習用インスタンスの上限が **0** になっていて、06 章の学習ジョブが起動できないことがあります。

1. コンソールで **Service Quotas** を開き、リージョンが **東京** になっていることを確認します。
2. **AWS のサービス** → **Amazon SageMaker** を選びます。
3. 検索欄に `ml.m5.large for training job usage` と入力し、**適用されたアカウントレベルのクォータ値** が **1 以上** であることを確認します。
4. 検索欄に `serverless` と入力し、サーバーレスエンドポイントの同時実行数に関するクォータが **2 以上** であることを確認します。

> [!IMPORTANT]
> 0 の場合は、講師に相談してください。引き上げの申請（**クォータの引き上げをリクエスト**）は、反映まで数日かかることがあります。早めに確認しておきましょう。

## 6. CDK の依存パッケージをインストールする

```bash
cd infra
npm install
```

インストールが終わったら、CDK が動くことを確認します。

```bash
npx cdk --version
```

## 7. CDK のブートストラップ（アカウントごとに 1 回だけ）

CDK は、デプロイに使うファイル（Lambda のコードなど）を置く S3 バケットや IAM ロールを、事前に作っておく必要があります。これを **ブートストラップ** と呼びます。

```bash
npx cdk bootstrap
```

`Environment aws://123456789012/ap-northeast-1 bootstrapped.` のように表示されれば成功です。
すでに実行済みのアカウントでは「no changes」と表示されますが、問題ありません。

## 8. Python の仮想環境を用意する

学生の PC で動かすスクリプト（`device/` のシミュレーターと、`tools/` の機械学習のスクリプト）用に、Python の **仮想環境 (venv)** を **教材フォルダの直下** に 1 つ作ります。

```bash
cd ..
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
pip install -r device/requirements.txt -r tools/requirements.txt
```

- `awsiotsdk`：AWS IoT Device SDK for Python v2。MQTT で IoT Core に接続するのに使います。
- `boto3`：AWS SDK for Python。証明書の作成や、SageMaker の操作に使います。

> [!TIP]
> PowerShell で「スクリプトの実行が無効」と表示される場合は、`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` を実行してから、もう一度有効化してください。

> [!IMPORTANT]
> 新しいターミナルを開いたときは、**毎回、仮想環境を有効化** してから Python のスクリプトを実行します。`ModuleNotFoundError: No module named 'boto3'` と表示されたら、有効化を忘れています。

---

## ✅ チェックリスト

- [ ] `aws sts get-caller-identity` で自分のアカウントが表示された
- [ ] リージョンが `ap-northeast-1` になっている
- [ ] 予算アラートを設定した
- [ ] SageMaker の学習用インスタンス（`ml.m5.large`）のクォータが 1 以上ある
- [ ] `npx cdk bootstrap` が成功した
- [ ] `.venv` を作り、`pip install` が成功した

## 💡 考えてみよう

- クラウドに「クォータ（上限）」があるのは、利用者にとってどんな良いことがあるでしょうか？
- `device/requirements.txt` で `boto3[crt]>=1.42.21` のように **下限のバージョン** を書いているのはなぜでしょうか？

<details>
<summary>解答例</summary>

- プログラムの間違い（無限ループで大量にサーバーを起動する、など）や、認証情報の漏えいによる不正利用があっても、被害（料金）が一定の範囲に収まります。AWS 側も、急な利用の増加に備えて準備ができます。
- 古いバージョンには、新しいサービスの API や新しいパラメーター（たとえばサーバーレス推論の設定）が含まれていないことがあるためです。逆に、上限を書かないことで、セキュリティの修正が入った新しいバージョンを使えます。

</details>

[← 01 全体像](01-overview.md) ｜ [目次](../README.md) ｜ [次へ：03 インフラ構築 →](03-deploy-infra.md)
