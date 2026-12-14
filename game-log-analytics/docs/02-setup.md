# 02 事前準備

[← 01 全体像](01-overview.md) ｜ [目次](../README.md) ｜ [次へ：03 インフラ構築 →](03-deploy-infra.md)

## この章のゴール

- 必要なツールがインストールされている
- AWS CLI から自分の AWS アカウントを操作できる
- 使いすぎを防ぐ **予算アラート** が設定されている
- Flink アプリに同梱する **Kinesis コネクタ（JAR ファイル）** がダウンロードできている

---

## 1. 必要なもの

| ツール | バージョンの目安 | 確認コマンド |
|---|---|---|
| AWS アカウント | 講師の指示に従う | ― |
| AWS CLI | v2 | `aws --version` |
| Node.js | 22 以上（LTS 推奨） | `node --version` |
| Python | 3.11 以上 | `python --version`（Mac は `python3 --version`） |
| エディタ | VS Code など | ― |

インストールされていないものは、各公式サイトからインストールしてください。

> [!NOTE]
> Flink のアプリは Python（PyFlink）で書いていますが、**動くのは AWS の上** です。学生の PC に Java や Apache Flink をインストールする必要はありません。

> [!TIP]
> Mac では `python` ではなく `python3` と打つ場合があります。この教材の `python` は、自分の環境に合わせて読み替えてください。

## 2. 教材フォルダを用意する

講師から配布されたフォルダ（`game-log-analytics`）を作業用の場所に置き、ターミナルで開きます。

```bash
cd game-log-analytics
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

`Account`（12 桁のアカウント ID）と `Arn` が表示されれば OK です。**アカウント ID は 04 章以降で使う** ので、メモしておきましょう（S3 バケットの名前に入ります）。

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

## 4. 予算アラートを設定する（必ず実施）

この教材は、時間単位で課金されるサービス（Flink・Kinesis）を使います。使いすぎを防ぐため、最初に **AWS Budgets** で予算アラートを作っておきましょう。

1. AWS マネジメントコンソールで **Billing and Cost Management** → **予算 (Budgets)** を開きます。
2. **予算を作成** → **テンプレートを使用** → **月次コスト予算** を選びます。
3. 予算額を **10 USD** など小さめにし、通知先に自分のメールアドレスを入れて作成します。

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

CDK は、デプロイに使うファイル（Lambda や Flink のコードなど）を置く S3 バケットや IAM ロールを、事前に作っておく必要があります。これを **ブートストラップ** と呼びます。

```bash
npx cdk bootstrap
```

`Environment aws://123456789012/ap-northeast-1 bootstrapped.` のように表示されれば成功です。
すでに実行済みのアカウントでは「no changes」と表示されますが、問題ありません。

## 7. Python の仮想環境を用意する

学生の PC で動かすスクリプト（シミュレーターなど）用に、Python の **仮想環境 (venv)** を作ります。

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

- `boto3`：AWS SDK for Python。Kinesis・S3・DynamoDB・Glue を操作するのに使います。

> [!TIP]
> PowerShell で「スクリプトの実行が無効」と表示される場合は、`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` を実行してから、もう一度有効化してください。

シミュレーターが動くか、**AWS に送らずに** 試してみましょう（`--dry-run`）。

```bash
python game_simulator.py --dry-run --minutes 0.2
```

JSON のイベントが何行か表示され、最後に「種類ごとの件数」が出れば OK です。

```text
{"event_id": "2df8…", "event_type": "kill", "ts": 1796715375350, "event_time": "2026-12-08T07:36:15.350Z", "player_id": "P90001", …}
…
止めました。種類ごとの件数:
  move           67 件
  kill           37 件
  login          31 件
  …
```

## 8. Flink の Kinesis コネクタをダウンロードする

Flink のアプリが Kinesis を読み書きするには、**コネクタ** と呼ばれる Java のライブラリ（JAR ファイル）が必要です。Apache Flink の公式コネクタを、Java のライブラリの公式配布サイト **Maven Central** からダウンロードします。

```bash
python fetch_flink_connector.py
```

```text
ダウンロード中: https://repo1.maven.org/maven2/org/apache/flink/flink-sql-connector-aws-kinesis-streams/5.0.0-1.20/flink-sql-connector-aws-kinesis-streams-5.0.0-1.20.jar
保存しました: …/game-log-analytics/flink/lib/flink-sql-connector-aws-kinesis-streams-5.0.0-1.20.jar（xx.x MB、SHA-1 OK）
```

- スクリプトは、Maven Central が公開している **SHA-1（ファイルの指紋）** と一致するかを確かめてから保存します。途中で壊れたファイルを使わないための確認です。
- JAR ファイルは大きいので、`.gitignore` で Git に入らないようにしています。

> [!IMPORTANT]
> このファイルがないままデプロイすると、`cdk deploy` の途中で `flink/lib/… がありません` という **警告** が表示され、05 章で Flink アプリを起動しても **失敗** します。必ず先にダウンロードしてください。

> [!NOTE]
> 学校のネットワークで Maven Central に接続できない場合は、講師から JAR ファイルを受け取り、`flink/lib/` に置いてください。

---

## ✅ チェックリスト

- [ ] `aws sts get-caller-identity` で自分のアカウントが表示され、アカウント ID をメモした
- [ ] リージョンが `ap-northeast-1` になっている
- [ ] 予算アラートを設定した
- [ ] `npx cdk bootstrap` が成功した
- [ ] `tools/.venv` を作り、`pip install` が成功した
- [ ] `game_simulator.py --dry-run` でイベントが表示された
- [ ] `flink/lib/` に JAR ファイルがある

## 💡 考えてみよう

- Python のパッケージを、PC 全体ではなく **仮想環境 (venv)** にインストールするのはなぜでしょうか？
- インターネットからダウンロードしたファイルの **SHA-1 などのハッシュ値** を確認すると、どんな事故を防げるでしょうか？

<details>
<summary>解答例</summary>

- プロジェクトごとに必要なパッケージやバージョンが違っても、ぶつからずに済むからです。不要になったら `.venv` フォルダを消すだけで元に戻せます。
- ダウンロードの途中でファイルが壊れた場合や、配布元とは違うファイルにすり替わっていた場合に気づけます。壊れた JAR を同梱すると、Flink アプリが起動時に原因の分かりにくいエラーで止まってしまいます。

</details>

[← 01 全体像](01-overview.md) ｜ [目次](../README.md) ｜ [次へ：03 インフラ構築 →](03-deploy-infra.md)
