# 02 事前準備

[← 01 全体像](01-overview.md) ｜ [目次](../README.md) ｜ [次へ：03 インフラ構築 →](03-deploy-infra.md)

## この章のゴール

- 必要なツールがインストールされている
- AWS CLI から自分の AWS アカウントを操作できる
- 使いすぎを防ぐ **予算アラート** が設定されている
- この教材で使う **2 つのモデル（Claude と Titan）を呼び出せる** ことを確認できている

---

## 1. 必要なもの

| ツール | バージョンの目安 | 確認コマンド |
|---|---|---|
| AWS アカウント | 講師の指示に従う | ― |
| AWS CLI | v2（新しいもの） | `aws --version` |
| Node.js | 22 以上（LTS 推奨） | `node --version` |
| Python | 3.11 以上 | `python --version`（Mac は `python3 --version`） |
| ブラウザ | Chrome / Edge / Safari など | ― |
| エディタ | VS Code など | ― |

インストールされていないものは、各公式サイトからインストールしてください。

> [!TIP]
> Mac では `python` ではなく `python3` と打つ場合があります。この教材の `python` は、自分の環境に合わせて読み替えてください。

## 2. 教材フォルダを用意する

講師から配布されたフォルダ（`manual-qa-assistant`）を作業用の場所に置き、ターミナルで開きます。

```bash
cd manual-qa-assistant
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

この教材は **東京リージョン (ap-northeast-1)** で動かします。リージョンを確認・設定しておきます。

```bash
aws configure get region
aws configure set region ap-northeast-1
```

> [!NOTE]
> SSO やプロファイルを使っている場合は、以降のコマンドに `--profile 名前` を付けるか、環境変数 `AWS_PROFILE` を設定してください。

## 4. 予算アラートを設定する（強く推奨）

使いすぎを防ぐため、最初に **AWS Budgets** で予算アラートを作っておきましょう。

1. AWS マネジメントコンソールで **Billing and Cost Management** → **予算 (Budgets)** を開きます。
2. **予算を作成** → **テンプレートを使用** → **月次コスト予算** を選びます。
3. 予算額を **5 USD** など小さめにし、通知先に自分のメールアドレスを入れて作成します。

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

- `boto3`：AWS SDK for Python。S3 へのアップロードや Bedrock の呼び出しに使います。

> [!TIP]
> PowerShell で「スクリプトの実行が無効」と表示される場合は、`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` を実行してから、もう一度有効化してください。

## 6. モデルの利用を開始する

Amazon Bedrock のモデルは、**そのアカウントで最初に呼び出したときに、自動で利用が開始** されます。以前のような「モデルアクセス」の画面で 1 つずつ申請する手順は、基本的に不要になりました。

ただし、次の点に注意が必要です。

| 注意点 | 内容 |
|---|---|
| 最初に呼び出す人の権限 | Anthropic など他社のモデルは、最初の呼び出しのときに **AWS Marketplace の購読（Subscribe）** が自動で行われます。そのため、最初に呼び出すユーザーには `aws-marketplace:Subscribe` などの権限が必要です |
| 支払い方法 | アカウントに **有効な支払い方法** が登録されている必要があります |
| ユースケースの提出 | Anthropic の **古い世代のモデル**（Claude Haiku 4.5 など）は、初回に「ユースケースの詳細」のフォームを 1 回提出する必要があります。この教材の **Claude Haiku 5.5 では不要** です |

この教材で作る **Lambda のロールには Marketplace の権限を付けていません**。そこで、デプロイの前に **自分で 1 回ずつ呼び出して**、利用を開始しておきます。

### 6-1. コンソールのプレイグラウンドで試す

1. AWS マネジメントコンソールで **Amazon Bedrock** を開き、リージョンが **東京** になっていることを確認します。
2. 左のメニューから **プレイグラウンド** → **チャット / テキスト** を開きます。
3. モデルの選択で **Anthropic** → **Claude Haiku 5.5** を選びます。推論の方法（推論プロファイル）が選べる場合は **日本（JP）** のものを選びます。
4. 「こんにちは」と送って、返事が返ってくれば利用開始です。

> [!NOTE]
> コンソールの画面構成は変わることがあります。見つからない場合は、次の 6-2 のスクリプトだけでも利用を開始できます。

### 6-2. スクリプトで 2 つのモデルを確認する

`tools` フォルダで（venv を有効にしたまま）、次を実行します。

```bash
python check_models.py
```

次のように 2 つとも `OK` と表示されれば準備完了です。

```text
リージョン: ap-northeast-1
① 回答生成モデル: jp.anthropic.claude-haiku-5-5
   OK 応答: 準備できました  (入力 21 / 出力 8 トークン)
② 埋め込みモデル: amazon.titan-embed-text-v2:0
   OK 1024 次元のベクトル: [-0.041, 0.018, 0.062, -0.007, …]
```

このスクリプトは、`infra/cdk.json` に書かれたモデル ID を読んで、

- ① **Claude Haiku 5.5** に Converse API で話しかける
- ② **Titan Text Embeddings V2** で「宿泊費の上限」という文章を 1,024 個の数字（ベクトル）に変える

という 2 つを行います。

> [!IMPORTANT]
> モデル ID の先頭の **`jp.`** は、**日本国内（東京・大阪）のリージョンだけで処理する** 推論プロファイルという意味です。Claude Haiku 5.5 は、東京リージョンでは推論プロファイル経由でしか呼び出せません（`anthropic.claude-haiku-5-5` をそのまま指定するとエラーになります）。

`AccessDeniedException` になった場合は、次を確認してください。

- 自分のユーザー（ロール）に Bedrock と AWS Marketplace の権限があるか（組織のアカウントでは講師に確認）
- アカウントに支払い方法が登録されているか
- 数分待ってからもう一度実行する（利用開始の処理に時間がかかることがあります）

利用できる推論プロファイルは、次のコマンドでも確認できます。

```bash
aws bedrock list-inference-profiles --region ap-northeast-1 --query "inferenceProfileSummaries[?contains(inferenceProfileId, 'haiku')].[inferenceProfileId,status]" --output table
```

> [!NOTE]
> **思考モード（thinking）について**：Claude の新しい世代のモデルは、答える前に「考える」思考モードが既定で有効になっています。手順書の Q&A では速さと費用を優先したいので、この教材では `infra/cdk.json` の `generationAdditionalFields` で **思考モードをオフ** にしています。思考に使ったトークンも出力として課金されるためです。

## 7. CDK の依存パッケージをインストールする

ターミナルで教材フォルダに戻り、`infra` フォルダに移動します。

```bash
cd ../infra
npm install
```

インストールが終わったら、CDK が動くことを確認します。

```bash
npx cdk --version
```

## 8. CDK のブートストラップ（アカウントごとに 1 回だけ）

CDK は、デプロイに使うファイル（Lambda のコードなど）を置く S3 バケットや IAM ロールを、事前に作っておく必要があります。これを **ブートストラップ** と呼びます。

```bash
npx cdk bootstrap
```

`Environment aws://xxxxxxxxxxxx/ap-northeast-1 bootstrapped.` のように表示されれば成功です（数字は自分のアカウント ID）。
すでに実行済みのアカウントでは「no changes」と表示されますが、問題ありません。

---

## ✅ チェックリスト

- [ ] `aws sts get-caller-identity` で自分のアカウントが表示された
- [ ] リージョンが `ap-northeast-1` になっている
- [ ] 予算アラートを設定した
- [ ] `tools/.venv` を作り、`pip install` が成功した
- [ ] `python check_models.py` で 2 つのモデルが `OK` になった
- [ ] `npx cdk bootstrap` が成功した

## 💡 考えてみよう

- `jp.` の推論プロファイルを使うと、処理は日本国内のリージョンに限られます。社内の手順書を扱うアプリで、これが大事になるのはなぜでしょうか？
- Lambda のロールに AWS Marketplace の権限を付けず、人が先にモデルの利用を開始しておくようにしたのは、なぜでしょうか？

<details>
<summary>解答例</summary>

- 社内の情報（質問の内容や手順書の抜粋）が国外のリージョンで処理されると、会社の規程や契約で「データは国内で扱う」と決められている場合に問題になることがあります。`jp.` のプロファイルなら、東京と大阪の間だけで処理されます。
- 新しいモデルの購読（利用開始）は、費用や利用規約にかかわる操作です。アプリのロールには「決められたモデルを呼び出す」だけの **最小限の権限** を与え、利用を始めるかどうかは人が判断するほうが安全です。

</details>

[← 01 全体像](01-overview.md) ｜ [目次](../README.md) ｜ [次へ：03 インフラ構築 →](03-deploy-infra.md)
