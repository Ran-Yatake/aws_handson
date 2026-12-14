# 02 事前準備

[← 01 全体像](01-overview.md) ｜ [目次](../README.md) ｜ [次へ：03 インフラ構築 →](03-deploy-infra.md)

## この章のゴール

- 必要なツールがインストールされている
- AWS CLI から自分の AWS アカウントを操作できる
- 使いすぎを防ぐ **予算アラート** が設定されている
- ログを生成するスクリプトを動かす **Python の仮想環境** ができている

---

## 1. 必要なもの

| ツール | バージョンの目安 | 確認コマンド |
|---|---|---|
| AWS アカウント | 講師の指示に従う | ― |
| AWS CLI | v2 | `aws --version` |
| Node.js | 22 以上（LTS 推奨） | `node --version` |
| Python | 3.11 以上 | `python --version`（Mac は `python3 --version`） |
| Git（任意） | 最新 | `git --version` |
| エディタ | VS Code など | ― |
| ブラウザ | Chrome・Edge・Firefox・Safari など | ― |

インストールされていないものは、各公式サイトからインストールしてください。

> [!TIP]
> Mac では `python` ではなく `python3` と打つ場合があります。この教材の `python` は、自分の環境に合わせて読み替えてください。

## 2. 教材フォルダを用意する

講師から配布されたフォルダ（`web-log-dwh`）を作業用の場所に置き、ターミナルで開きます。

```bash
cd web-log-dwh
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

```json
{
    "UserId": "AIDA...",
    "Account": "123456789012",
    "Arn": "arn:aws:iam::123456789012:user/student01"
}
```

`Account`（12 桁のアカウント ID）は、後の章で **S3 バケット名の一部** として使います。メモしておきましょう。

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

使いすぎを防ぐため、最初に **AWS Budgets** で予算アラートを作っておきましょう。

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

CDK は、デプロイに使うファイル（Lambda のコードなど）を置く S3 バケットや IAM ロールを、事前に作っておく必要があります。これを **ブートストラップ** と呼びます。

```bash
npx cdk bootstrap
```

`Environment aws://123456789012/ap-northeast-1 bootstrapped.` のように表示されれば成功です。
すでに実行済みのアカウントでは「no changes」と表示されますが、問題ありません。

## 7. Python の仮想環境を用意する

学生の PC で動かすスクリプト（ログを生成して送る `generate_logs.py`、形式を比べる `compare_formats.py`）用に、Python の **仮想環境 (venv)** を作ります。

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

- `boto3`：AWS SDK for Python。Firehose にログを送ったり、Athena でクエリを実行したりするのに使います。

> [!TIP]
> PowerShell で「スクリプトの実行が無効」と表示される場合は、`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` を実行してから、もう一度有効化してください。

## 8. ログの生成を試してみる（AWS には送らない）

本番の送信は 04 章で行います。ここでは、**ファイルに書き出すだけ** のモードで、スクリプトが動くことを確認しておきましょう。AWS は使わないので、料金はかかりません。

```bash
python generate_logs.py --days 1 --sessions-per-day 500 --out try.jsonl
```

```text
2026-12-07 〜 2026-12-07 の 1 日分を生成します
（障害が起きる日: 2026-12-05 の 20 時台）
  2026-12-07: 1,543 行
合計 1,543 行を try.jsonl に書き出しました
```

`try.jsonl` をエディタで開いて、1 行に 1 つずつ JSON が並んでいることを確認してください。この形式を **JSON Lines** と呼びます。

> [!NOTE]
> 日付と行数は、実行した日によって変わります（前日までの分を生成します）。`try.jsonl` は確認が終わったら削除してかまいません（`.gitignore` で Git の管理対象から外してあります）。

---

## ✅ チェックリスト

- [ ] `aws sts get-caller-identity` で自分のアカウントが表示され、アカウント ID をメモした
- [ ] リージョンが `ap-northeast-1` になっている
- [ ] 予算アラートを設定した
- [ ] `npx cdk bootstrap` が成功した
- [ ] `tools/.venv` を作り、`pip install` が成功した
- [ ] `generate_logs.py --out` で、ログのファイルを作れた

## 💡 考えてみよう

- `generate_logs.py` は、`--seed` が同じなら毎回 **まったく同じログ** を作ります。教材でこうしているのは、なぜだと思いますか？

<details>
<summary>解答例</summary>

クラス全員が同じデータで分析できるので、「PV が何件になったか」「障害はいつか」といった答え合わせができるからです。また、何かおかしな結果が出たときに、同じデータでもう一度試して原因を調べられます（**再現性**）。

</details>

[← 01 全体像](01-overview.md) ｜ [目次](../README.md) ｜ [次へ：03 インフラ構築 →](03-deploy-infra.md)
