# 02 事前準備

[← 01 全体像](01-overview.md) ｜ [目次](../README.md) ｜ [次へ：03 インフラ構築 →](03-deploy-infra.md)

## この章のゴール

- 必要なツール（**Go を含む**）がインストールされている
- AWS CLI から自分の AWS アカウントを操作できる
- 使いすぎを防ぐ **予算アラート** が設定されている
- ゲームサーバー（Go）が **ビルドできる** ことを確認できている

---

## 1. 必要なもの

| ツール | バージョンの目安 | 確認コマンド |
|---|---|---|
| AWS アカウント | 講師の指示に従う | ― |
| AWS CLI | v2（新しいもの） | `aws --version` |
| Node.js | 22 以上（LTS 推奨） | `node --version` |
| Python | 3.11 以上 | `python --version`（Mac は `python3 --version`） |
| **Go** | **1.26 以上** | `go version` |
| ブラウザ | Chrome / Edge / Safari など | ― |
| エディタ | VS Code など（Go の拡張機能があると読みやすい） | ― |

インストールされていないものは、各公式サイトからインストールしてください。Go は公式サイト（go.dev）のインストーラーを使うのが簡単です。

> [!IMPORTANT]
> ゲームサーバーが使う **Amazon GameLift Servers の Server SDK for Go** は、**Go 1.26 以上** が必要です。古い Go が入っている場合は、新しいものを入れ直してください。

> [!TIP]
> Mac では `python` ではなく `python3` と打つ場合があります。この教材の `python` は、自分の環境に合わせて読み替えてください。

## 2. 教材フォルダを用意する

講師から配布されたフォルダ（`game-matchmaking`）を作業用の場所に置き、ターミナルで開きます。

```bash
cd game-matchmaking
```

以降、コマンドは **このフォルダを起点に** 説明します。この教材では、ターミナルを **3〜4 つ** 同時に使う場面があります（ゲームサーバー用・プレイヤー用 2 つ・ボット用）。VS Code のターミナルを分割すると便利です。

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
> SSO やプロファイルを使っている場合は、以降のコマンドに `--profile 名前` を付けるか、環境変数 `AWS_PROFILE` を設定してください。`tools/` のスクリプトも `AWS_PROFILE` を読みます。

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

- `boto3`：AWS SDK for Python。Cognito・GameLift・Lambda・DynamoDB の操作に使います。

それ以外（HTTP の呼び出し、TCP の通信、JSON）は、Python の **標準ライブラリだけ** で書いてあります。

> [!TIP]
> PowerShell で「スクリプトの実行が無効」と表示される場合は、`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` を実行してから、もう一度有効化してください。
> ターミナルを新しく開いたときは、`tools` フォルダで **毎回 venv を有効化** してください。

## 6. ゲームサーバーをビルドする

ゲームサーバーは `server/` フォルダの Go のプログラムです。新しいターミナルを開いて、`server` フォルダに移動します。

```bash
cd server
go mod tidy
```

`go mod tidy` は、`go.mod` に書かれた **Amazon GameLift Servers の Server SDK for Go**（`github.com/amazon-gamelift/amazon-gamelift-servers-go-server-sdk/v5`）と、それが使うライブラリをダウンロードし、`go.sum` を作ります。

続けて、実行ファイルを作ります。

**Windows**

```powershell
go build -o starpick-server.exe .
```

**Mac / Linux**

```bash
go build -o starpick-server .
```

エラーが出ずに `starpick-server.exe`（Mac / Linux は `starpick-server`）ができれば OK です。

> [!NOTE]
> `go: go.mod requires go >= 1.26` のようなエラーが出た場合は、Go のバージョンが古いです。1 の表を確認して、Go を新しくしてください。

> [!TIP]
> Windows では、初めてゲームサーバーを動かしたときに **「Windows セキュリティの重要な警告」**（ファイアウォール）が出ることがあります。自分の PC の中だけで遊ぶ（`127.0.0.1`）なら、許可しなくても動きます。教室の別の PC から接続させたいときだけ、**プライベートネットワーク** で許可してください。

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
- [ ] `go version` が 1.26 以上で、`starpick-server` のビルドが成功した
- [ ] `npx cdk bootstrap` が成功した

## 💡 考えてみよう

- クライアントやツールは Python、ゲームサーバーは Go と、言語を分けています。ゲームサーバーに「Server SDK がある言語」を使わなければならないのは、なぜでしょうか？
- Go は、ビルドすると 1 つの実行ファイルになります。これはゲームサーバーを配るときに、どんな良いところがあるでしょうか？

<details>
<summary>解答例</summary>

- ゲームサーバーは、GameLift Servers と常につながって「準備できた」「試合を始める」「このプレイヤーは本物か」「終わった」といったやり取りをします。このやり取りの手順（WebSocket の上のメッセージ）は Server SDK が受け持っているので、SDK がある言語なら自分で通信の細かい部分を書かずに済みます。クライアントは GameLift Servers と直接話さず、自分たちの API とゲームサーバーとだけ話すので、どの言語でもかまいません。
- 動かす PC やサーバーに Go や追加のライブラリを入れなくても、実行ファイルを 1 つコピーするだけで動きます。マネージド EC2 フリートに移るときも、ビルドのアップロードが簡単です（09 章）。

</details>

[← 01 全体像](01-overview.md) ｜ [目次](../README.md) ｜ [次へ：03 インフラ構築 →](03-deploy-infra.md)
