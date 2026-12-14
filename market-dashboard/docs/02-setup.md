# 02 事前準備

[← 01 全体像](01-overview.md) ｜ [目次](../README.md) ｜ [次へ：03 インフラ構築 →](03-deploy-infra.md)

## この章のゴール

- 必要なツールがインストールされている
- AWS CLI から自分の AWS アカウントを操作できる
- 使いすぎを防ぐ **予算アラート** が設定されている
- Flink のアプリに同梱する **Kinesis コネクタ（JAR）** を用意できている

---

## 1. 必要なもの

| ツール | バージョンの目安 | 確認コマンド |
|---|---|---|
| AWS アカウント | 講師の指示に従う | ― |
| AWS CLI | v2 | `aws --version` |
| Node.js | 22 以上（LTS 推奨） | `node --version` |
| Python | 3.11 以上 | `python --version`（Mac は `python3 --version`） |
| Web ブラウザ | Chrome / Edge / Safari / Firefox の最新版 | ― |
| エディタ | VS Code など | ― |

インストールされていないものは、各公式サイトからインストールしてください。

> [!NOTE]
> Flink のアプリは **AWS 上で** 動かすので、学生の PC に Java や Apache Flink をインストールする必要はありません。

> [!TIP]
> Mac では `python` ではなく `python3` と打つ場合があります。この教材の `python` は、自分の環境に合わせて読み替えてください。

## 2. 教材フォルダを用意する

講師から配布されたフォルダ（`market-dashboard`）を作業用の場所に置き、ターミナルで開きます。

```bash
cd market-dashboard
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
> SSO やプロファイルを使っている場合は、以降のコマンドに `--profile 名前` を付けるか、環境変数 `AWS_PROFILE` を設定してください。

## 4. 予算アラートを設定する（強く推奨）

この教材の Flink のアプリは、**動かしたままにすると料金が大きくなりやすい** リソースです。最初に **AWS Budgets** で予算アラートを作っておきましょう。

1. AWS マネジメントコンソールで **Billing and Cost Management** → **予算 (Budgets)** を開きます。
2. **予算を作成** → **テンプレートを使用** → **月次コスト予算** を選びます。
3. 予算額を **5 USD** など小さめにし、通知先に自分のメールアドレスを入れて作成します。

> [!NOTE]
> 学校や組織のアカウントでは、この画面を開けない場合があります。その場合は講師に確認してください。

## 5. CDK の依存パッケージをインストールする

```bash
cd infra
npm install
```

インストールが終わったら、CDK が動くことを確認します。

```bash
npx cdk --version
```

## 6. CDK のブートストラップ（アカウントごとに 1 回だけ）

CDK は、デプロイに使うファイル（Lambda のコードや、Flink のアプリの zip など）を置く S3 バケットや IAM ロールを、事前に作っておく必要があります。これを **ブートストラップ** と呼びます。

```bash
npx cdk bootstrap
```

`Environment aws://123456789012/ap-northeast-1 bootstrapped.` のように表示されれば成功です。
すでに実行済みのアカウントでは「no changes」と表示されますが、問題ありません。

## 7. Python の仮想環境を用意する

学生の PC で動かすスクリプト（ティックを送る `ticker.py` など）用に、Python の **仮想環境 (venv)** を作ります。

```bash
cd ../tools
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

- `boto3`：AWS SDK for Python。Kinesis にティックを送るのに使います。

> [!TIP]
> PowerShell で「スクリプトの実行が無効」と表示される場合は、`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` を実行してから、もう一度有効化してください。

## 8. Flink の Kinesis コネクタをダウンロードする

Flink のアプリは Python（PyFlink）で書きますが、Kinesis を読み書きする部分は、Java で書かれた **コネクタ**（JAR ファイル）が担当します。Managed Service for Apache Flink では、**コネクタをアプリの zip に同梱する** 決まりになっています（`pip install` のように、AWS 側で自動的に入れてはくれません）。

`tools` フォルダで、仮想環境を有効にしたまま実行します。

```bash
python download_connector.py
```

```text
ダウンロード中: https://repo1.maven.org/maven2/org/apache/flink/flink-sql-connector-aws-kinesis-streams/5.1.0-1.20/flink-sql-connector-aws-kinesis-streams-5.1.0-1.20.jar
保存しました: …/market-dashboard/flink/lib/flink-sql-connector-aws-kinesis-streams-5.1.0-1.20.jar（11.1 MB）
```

- ダウンロード元は、Java のライブラリの公式の配布場所 **Maven Central** です。
- ダウンロードしたファイルが壊れていないか（すり替えられていないか）を、**ハッシュ値 (SHA-1)** で確認しています。
- ファイル名の `5.1.0-1.20` は「コネクタの版 5.1.0、Flink 1.20 用」という意味です。Flink の版とコネクタの版は **組み合わせが決まっている** ので、勝手に別の版に変えないでください。

> [!IMPORTANT]
> このファイルがないと、03 章の `cdk deploy` が「Flink のコネクタが見つかりません」というエラーで止まります（デプロイしてから Flink が起動に失敗するのを防ぐためのチェックです）。

---

## ✅ チェックリスト

- [ ] `aws sts get-caller-identity` で自分のアカウントが表示された
- [ ] リージョンが `ap-northeast-1` になっている
- [ ] 予算アラートを設定した
- [ ] `npx cdk bootstrap` が成功した
- [ ] `tools/.venv` を作り、`pip install` が成功した
- [ ] `flink/lib/` に `flink-sql-connector-aws-kinesis-streams-5.1.0-1.20.jar` がある

## 💡 考えてみよう

- `download_connector.py` は、なぜダウンロードしたファイルのハッシュ値を確かめているのでしょうか？
- コネクタを AWS 側で自動的に入れてくれず、zip に同梱する決まりになっているのは、どんな利点があるからでしょうか？

<details>
<summary>解答例</summary>

- 通信の途中でファイルが壊れたり、悪意のあるファイルにすり替えられたりしていないことを確かめるためです。公開されているハッシュ値と一致すれば、配布元と同じファイルだと分かります。
- アプリが使うライブラリの版を、アプリ自身が決められるからです。AWS 側の更新で、知らないうちにライブラリの版が変わって動かなくなる、ということが起きません（「動いたときと同じものを、いつでも再現できる」）。

</details>

[← 01 全体像](01-overview.md) ｜ [目次](../README.md) ｜ [次へ：03 インフラ構築 →](03-deploy-infra.md)
