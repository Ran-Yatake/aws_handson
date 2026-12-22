# 02 事前準備

[← 01 全体像](01-overview.md) ｜ [目次](../README.md) ｜ [次へ：03 はじめての Lambda 関数 →](03-first-lambda.md)

## この章のゴール

- **ルートユーザー** に **MFA** を設定し、ふだんの作業には使わないことにした
- 作業用のユーザー（**IAM Identity Center** のユーザー、または **IAM ユーザー**）でサインインできる
- 使いすぎを防ぐ **予算アラート** が設定されている
- コンソールのリージョンを **東京** にした
- API を呼ぶための **curl**（または PowerShell の **Invoke-RestMethod**）が使える
- （任意）確認用の **AWS CLI** と、`tools/` 用の **Python の仮想環境** が使える

---

## 1. 必要なもの

| もの | 説明 |
|---|---|
| AWS アカウント | **自分専用の学習用アカウント**（講師の指示に従う） |
| ブラウザ | Chrome・Edge・Firefox・Safari の新しいもの（06 章で開発者ツールを使う） |
| メールアドレス | 予算アラートを受け取る **自分の** アドレス |
| スマートフォン | MFA のアプリ（認証アプリ）を入れる。パスキーやセキュリティキーでも可 |
| curl | Windows 10 / 11・Mac・Linux に最初から入っている（Windows では `curl.exe`） |
| Python 3.11 以上 | 06 章で画面を開くのに使う（`python -m http.server`）。`tools/` のスクリプトにも使う |
| （任意）AWS CLI v2 | 確認用のコマンドに使う。インストールしなくても **AWS CloudShell** で代用できる |
| （07 章で必要）Node.js 22 以上 | CDK に使う。07 章で準備する |

> [!NOTE]
> **コンソールの画面は、ときどき変わります**。この教材のボタン名・メニュー名は **執筆時点の日本語の表示**（括弧の中は英語の表示）です。名前や位置が少し違っていても、近い名前のものを探してください。言語は、コンソールの右上の歯車（**設定**）→ **言語** で切り替えられます。

## 2. ルートユーザー・作業用のユーザー・予算アラート

この 3 つは、入門編「[はじめての EC2 で Web サイトを公開しよう](../../ec2-web-hosting/docs/02-setup.md)」の 02 章と同じ手順です。**すでに済ませた人は、確認だけして次の節へ** 進んでください。まだの人は、リンク先の手順（2〜4 節）で行います。要点は次のとおりです。

### ① ルートユーザーに MFA を付ける

1. ルートユーザーでサインインし、右上のアカウント名 → **セキュリティ認証情報**（Security credentials）を開きます。
2. **MFA デバイスの割り当て**（Assign MFA device）から、認証アプリ（またはパスキー・セキュリティキー）を登録します。

> [!CAUTION]
> **ルートユーザーで、ふだんの作業をしないでください**。ルートユーザーの **アクセスキーは作りません**。

### ② 作業用のユーザーを用意する

講師の指示に従って、**IAM Identity Center のユーザー**（おすすめ）か **IAM ユーザー** を作り、**AdministratorAccess** を割り当てて、そのユーザーにも **MFA** を設定します。以降の作業は、すべてこのユーザーで行います。

> [!WARNING]
> **AdministratorAccess** は「ほぼ何でもできる」権限で、**学習用の簡略化** です。本番では、仕事に必要な権限だけを与える **最小権限** にします。この教材でも、**Lambda に渡す権限** は 04 章で最小権限にします。

### ③ 予算アラートを作る（必須）

1. コンソールの検索欄で `Billing` と入力し、**Billing and Cost Management** → **予算**（Budgets）→ **予算を作成** を押します。
2. **テンプレートを使用 (シンプル)** → **月次コスト予算** を選び、予算額に **5**（USD）などの小さな金額と、自分のメールアドレスを入れて作成します。

> [!NOTE]
> **無料利用枠** の仕組みは、執筆時点で「2025 年 7 月 15 日以降に作ったアカウントは **無料プラン** とクレジット、それより前のアカウントは **12 か月の無料利用枠**」です。**Lambda**（毎月 100 万リクエストなど）や **DynamoDB**（25 GB の保存など）には、期限のない無料枠もあります。変わることがあるので、[AWS 無料利用枠](https://aws.amazon.com/free/) の公式ページで確認してください。

## 3. リージョンを東京にする

コンソールの右上のリージョンの表示を押し、**アジアパシフィック (東京) ap-northeast-1** を選びます。この教材の作業は、すべて東京リージョンで行います。

> [!TIP]
> Lambda・API Gateway・DynamoDB は **リージョンごと** のサービスです。「作った関数が見当たらない」ときは、まずリージョンを確かめましょう。IAM は **グローバル**（リージョンに関係しない）なサービスです。

## 4. API を呼ぶ道具を確かめる（curl と Invoke-RestMethod）

05 章からは、作った API を **コマンドで呼びます**。この教材では、**bash（Mac・Linux・CloudShell）では curl**、**Windows の PowerShell では Invoke-RestMethod** を使います。

**Mac / Linux（bash）**

```bash
curl --version
```

**Windows（PowerShell）**

```powershell
curl.exe --version
Invoke-RestMethod -Uri "https://checkip.amazonaws.com/"
```

> [!IMPORTANT]
> Windows PowerShell 5.1 では、`curl` と打つと **Invoke-WebRequest の別名** が動き、curl とは違う動きをします。curl を使いたいときは、必ず **`curl.exe`** と打ってください。この教材の PowerShell の例は、PowerShell らしく **Invoke-RestMethod** で書いています（応答の JSON を自動でオブジェクトにしてくれます）。

`Invoke-RestMethod` で、あなたの PC のグローバル IP アドレス（例：`203.0.113.10`）が表示されれば OK です。

## 5. （任意）確認用の AWS CLI を用意する

この教材の手順は、すべてコンソールでできます。CLI のコマンドは、**作ったものを確かめるため** に補助的に出てきます。

- **いちばん簡単な方法**：コンソールの上のバーにある **CloudShell** のアイコン（`>_`）を押すと、ブラウザの中に AWS CLI が使えるターミナルが開きます。bash 用のコマンドは、そのまま貼り付けられます。
- **自分の PC に入れる方法**：[AWS CLI のインストール](https://docs.aws.amazon.com/ja_jp/cli/latest/userguide/getting-started-install.html) の手順で **AWS CLI v2** を入れ、`aws configure sso`（IAM Identity Center）または `aws login`（コンソールのサインイン情報）で認証情報を設定します。

設定できたら、次のコマンドで確認します（PowerShell・bash 共通）。

```bash
aws sts get-caller-identity
aws configure set region ap-northeast-1
```

`Arn` が `...:root` で終わっていたら、**ルートユーザーの認証情報** を使っています。作業用のユーザーに切り替えてください。

> [!IMPORTANT]
> この教材では、**アクセスキー（長期の認証情報）を作らずに進められます**。Lambda の中のコードにも、アクセスキーは書きません（04 章の **実行ロール** を使います）。

> [!NOTE]
> この教材の CLI のコマンドは、**1 行で書けるものは PowerShell と bash で同じ** です。`--query` の中の文字列は **シングルクォート（'）** で囲んでいるので、どちらのシェルでも動きます。違いがあるところは、両方を載せています。

## 6. Python の仮想環境を用意する

`tools/` には、API にまとめて投稿するスクリプト・同時にたくさん呼ぶスクリプト・後片付けの確認のスクリプトがあります。

```bash
cd serverless-api-basics/tools
python -m venv .venv
```

仮想環境を **有効化** します。

**Windows (PowerShell)**

```powershell
.\.venv\Scripts\Activate.ps1
```

**Mac / Linux**

```bash
source .venv/bin/activate
```

プロンプトの先頭に `(.venv)` と表示されたら、パッケージを入れます。

```bash
pip install -r requirements.txt
```

| スクリプト | 何に使うか | 必要なもの | 章 |
|---|---|---|---|
| `seed.py` | サンプルのお知らせを 5 件まとめて投稿する | Python だけ（AWS の認証情報は不要） | 05 |
| `burst.py` | 同時にたくさん `GET /notices` を送り、ステータスコード・実行環境・応答時間を数える | Python だけ（AWS の認証情報は不要） | 06 |
| `leftovers.py` | この教材のリソースの消し残りを調べる（読むだけ） | boto3 と AWS の認証情報 | 08 |

> [!TIP]
> PowerShell で「スクリプトの実行が無効」と表示される場合は、`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` を実行してから、もう一度有効化してください。

---

## ✅ チェックリスト

- [ ] ルートユーザーに MFA を設定した
- [ ] 作業用のユーザー（Identity Center または IAM ユーザー）でサインインでき、そのユーザーにも MFA がある
- [ ] 予算アラート（月 5 USD など）を作った
- [ ] コンソールのリージョンが **東京** になっている
- [ ] `curl --version`（Windows は `curl.exe --version`）または `Invoke-RestMethod` が動いた
- [ ] `tools/.venv` を作り、`pip install -r requirements.txt` が終わった

## 💡 考えてみよう

- Lambda の中のプログラムから DynamoDB を使うとき、**アクセスキーをコードに書く** と、どんな危険があるでしょうか。
- 予算アラートは「使いすぎを **止める**」しくみでしょうか、「**知らせる**」しくみでしょうか。

<details>
<summary>解答例</summary>

- コードは、Git のリポジトリ・メール・画面の共有などで **人の目に触れやすい** ものです。アクセスキーが漏れると、そのキーの権限で **だれでも AWS を操作** できてしまいます（データの削除・高額なリソースの起動など）。また、キーは自動で入れ替わらないので、漏れたことに気づくまで使われ続けます。Lambda では **実行ロール** を使うと、**自動で入れ替わる一時的な認証情報** が渡されるので、コードにキーを書く必要がありません（04 章）。
- 基本は **知らせる** しくみです。予算を超えても、リソースは自動では止まりません（**予算アクション** を設定すると、IAM のポリシーを付けるなどの操作を自動で行うこともできます）。アラートが届いたら、**自分で確認して止める** 必要があります。

</details>

## 📝 SAA 試験のポイント

- **ルートユーザー** は日常の作業に使わない。**MFA を設定** し、**アクセスキーは作らない**。
- 人のサインインは **IAM Identity Center**（一時的な認証情報）が推奨。AWS のサービス（Lambda・EC2 など）には **IAM ロール** で権限を渡す。**アクセスキーをコードに書かない**。
- 権限は **最小権限の原則**。AdministratorAccess は学習用の簡略化。
- **AWS Budgets** は予算を超えそうなときに通知する（予算アクションで制御も可）。**Cost Explorer** は使った費用を分析する。
- Lambda・API Gateway・DynamoDB は **リージョン** ごと、IAM は **グローバル** なサービス。

[← 01 全体像](01-overview.md) ｜ [目次](../README.md) ｜ [次へ：03 はじめての Lambda 関数 →](03-first-lambda.md)
