# 02 事前準備

[← 01 全体像](01-overview.md) ｜ [目次](../README.md) ｜ [次へ：03 S3 の基本と静的ウェブサイトホスティング →](03-s3-website.md)

## この章のゴール

- **ルートユーザーを日常の作業に使わない** 理由を説明でき、ルートユーザーに **MFA** を設定した
- 作業用のユーザー（**IAM Identity Center** のユーザー、または IAM ユーザー）でサインインできる
- **AWS Budgets** の予算アラートを設定した
- （確認用）**AWS CLI** と **Python** が使え、教材のファイルが手元にある

---

> [!NOTE]
> すでに姉妹教材（入門編）で 1〜4 を済ませている人は、**5 と 6 だけ** 確認すれば OK です。

## 1. ルートユーザーを使わない・MFA を付ける

AWS アカウントを作ったときのメールアドレスでサインインするユーザーを **ルートユーザー** といいます。ルートユーザーは **何でもできる**（アカウントの削除・支払い方法の変更も）ため、乗っ取られると被害がとても大きくなります。

1. ルートユーザーでサインインし、右上のアカウント名 → **セキュリティ認証情報**（Security credentials）を開きます。
2. **多要素認証 (MFA)**（Multi-factor authentication）の **MFA デバイスの割り当て**（Assign MFA device）を選びます。
3. デバイス名（例：`root-phone`）を入れ、**認証アプリケーション**（Authenticator app）またはパスキー・セキュリティキーを選んで、画面の指示どおりに登録します。
4. ルートユーザーの **アクセスキーは作りません**（あれば削除します）。

> [!IMPORTANT]
> ここから先の作業は、**ルートユーザーではなく、次の 2 で作る作業用のユーザー** で行います。ルートユーザーは、請求の設定など **ルートユーザーにしかできない作業** のときだけ使います。

## 2. 作業用のユーザーを用意する

おすすめは **IAM Identity Center** のユーザーです（一時的な認証情報でサインインでき、長期のアクセスキーを持たなくてよい）。講師の指示がある場合は、そちらに従ってください。

**IAM Identity Center を使う場合（おすすめ）**

1. コンソールの上の検索で **IAM Identity Center** を開き、**有効にする**（Enable）を選びます（リージョンは **東京** を選んでおくと分かりやすいです）。
2. **ユーザー**（Users）→ **ユーザーを追加**（Add user）で、自分のユーザーを作ります（メールアドレスは自分のもの）。
3. **許可セット**（Permission sets）→ **許可セットを作成**（Create permission set）→ **事前定義された許可セット**（Predefined）で **AdministratorAccess** を選んで作ります。
4. **AWS アカウント**（AWS accounts）→ 自分のアカウントを選び → **ユーザーまたはグループを割り当て**（Assign users or groups）で、2 のユーザーと 3 の許可セットを割り当てます。
5. 届いたメールから招待を受け入れ、パスワードと **MFA** を設定します。
6. ダッシュボードの **AWS アクセスポータルの URL** をブックマークし、以後はそこからサインインします。

**IAM ユーザーを使う場合**

1. **IAM** → **ユーザー** → **ユーザーの作成** で、**AWS マネジメントコンソールへのユーザーアクセスを提供する** にチェックを入れて作ります。
2. 許可は、学習用なら **AdministratorAccess** をポリシーとして直接アタッチします（講師の指示に従ってください）。
3. 作ったユーザーでサインインし、**MFA** を設定します。

> [!WARNING]
> **AdministratorAccess** は、学習を簡単にするための **広い権限** です。本番では、仕事に必要な権限だけを与えます（**最小権限の原則**）。たとえば「サイトのファイルを更新する係」なら、そのバケットへの `s3:PutObject` と、CloudFront の無効化（`cloudfront:CreateInvalidation`）だけ、のようにします。

## 3. 予算アラートを設定する

使いすぎに早く気づけるように、**AWS Budgets** で予算アラートを設定します。

1. コンソールの検索で **Billing and Cost Management**（請求とコスト管理）を開き、**予算**（Budgets）→ **予算を作成**（Create budget）を選びます。
2. **テンプレートを使用**（Use a template）→ **月次コスト予算**（Monthly cost budget）を選びます。
3. 予算名（例：`monthly-study`）、予算額（例：`5` USD）、通知を受け取る **自分のメールアドレス** を入れて **予算を作成** します。

> [!TIP]
> 作業用のユーザーで請求の画面が見られない場合は、ルートユーザーで **アカウント** → **IAM ユーザーおよびロールによる請求情報へのアクセス** を有効にする必要があります（IAM Identity Center のユーザーでも同様です）。

> [!NOTE]
> **無料利用枠** のしくみは、2025 年 7 月から変わっています（新しいアカウントは「無料プラン」と「有料プラン」を選び、クレジットが付く。執筆時点）。自分のアカウントの状態は、**請求とコスト管理** のホームや [AWS 無料利用枠](https://aws.amazon.com/free/) のページで確かめてください。

## 4. コンソールの表示とリージョン

- 右上の歯車（**設定**）から、**言語** を **日本語** にできます。この教材は日本語の表示で書き、英語の表示を括弧で併記しています。
- 右上のリージョンは **アジアパシフィック (東京) ap-northeast-1** にします。
- **CloudFront は「グローバル」なサービス** です。CloudFront の画面ではリージョンの表示が **グローバル** になりますが、正常です。

> [!NOTE]
> AWS のコンソールは、画面の配置やボタンの名前が **ときどき変わります**。この教材の名前と少し違っても、似た名前のボタンを探してください。どうしても見つからないときは、講師に聞くか、公式ドキュメントを確かめましょう。

## 5. （確認用）AWS CLI と Python

本編はコンソールで進めますが、**確認用** にコマンドも使います。インストールしておきましょう。

- **AWS CLI v2**：[インストール手順](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html) に従ってインストールします。
- **Python 3.10 以上**：`tools/` のスクリプトで使います。
- **Node.js 22 以上**：07 章の CDK で使います（07 章の直前でもかまいません）。

インストールできたか確かめます。

```powershell
# PowerShell（Windows）
aws --version
python --version
node --version
curl.exe --version
```

```bash
# bash（macOS / Linux / WSL）
aws --version
python3 --version
node --version
curl --version
```

> [!TIP]
> PowerShell の `curl` は、`Invoke-WebRequest` の別名になっていることがあります。この教材では、PowerShell では必ず **`curl.exe`** と書きます。

CLI のサインイン（IAM Identity Center の場合）：

```bash
aws configure sso
# SSO session name: study
# SSO start URL: （AWS アクセスポータルの URL）
# SSO region: ap-northeast-1
# → ブラウザで許可 → アカウントと AdministratorAccess を選ぶ
# Default client Region: ap-northeast-1
# Profile name: study
```

以後、コマンドで使うプロファイルを指定します。

```powershell
# PowerShell
$env:AWS_PROFILE = "study"
aws sts get-caller-identity
```

```bash
# bash
export AWS_PROFILE=study
aws sts get-caller-identity
```

`"Arn": "arn:aws:sts::123456789012:assumed-role/AWSReservedSSO_AdministratorAccess_.../あなたの名前"` のように表示されれば OK です（`123456789012` の部分は自分のアカウント ID）。**`:root` と表示されたら、ルートユーザーの認証情報を使っています**。すぐにやめて、作業用のユーザーに切り替えてください。

> [!NOTE]
> IAM ユーザーの場合は、`aws login`（コンソールのサインインを使って一時的な認証情報を取得する。AWS CLI の新しい版の機能）か、講師の指示に従ってください。**アクセスキーを作る場合は、絶対に他人に見せたり、Git にコミットしたりしないでください**。

## 6. 教材のファイルと Python の準備

教材のフォルダ（`s3-cloudfront-site/`）を、講師の指示に従って手元に用意します。中に `site/`・`updates/`・`edge/`・`tools/` があることを確かめてください。

`tools` フォルダで、Python の仮想環境（venv）を作ります。

```powershell
# PowerShell
cd s3-cloudfront-site\tools
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python check_headers.py --help
```

```bash
# bash
cd s3-cloudfront-site/tools
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python check_headers.py --help
```

`usage: check_headers.py [-h] [--count COUNT] ...` と表示されれば準備完了です。

> [!TIP]
> PowerShell で `Activate.ps1` が「スクリプトの実行が無効」と言われたら、`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` を一度実行してから、もう一度試します（学校の PC では講師に確認してください）。

---

## ✅ チェックリスト

- [ ] ルートユーザーに MFA を設定し、アクセスキーがない
- [ ] 作業用のユーザー（IAM Identity Center または IAM ユーザー）でサインインできる
- [ ] 予算アラートを作った
- [ ] `aws sts get-caller-identity` で、ルートユーザー **ではない** ことを確かめた
- [ ] `python check_headers.py --help` が動いた

## 💡 考えてみよう

- 写真部の Web 係が 3 人に増えました。3 人で 1 つの IAM ユーザーを共有するのは、なぜよくないのでしょうか。
- 予算アラートを設定していれば、使いすぎは **止まる** でしょうか。

<details>
<summary>解答例</summary>

- **だれが何をしたか** が記録（CloudTrail）から分からなくなります。1 人が卒業・退部したときにパスワードを変えると、残りの 2 人も困ります。パスワードが漏れたときの影響も大きくなります。**1 人に 1 ユーザー** を作り、必要な権限だけを与えます（IAM Identity Center ならグループで管理できます）。
- **止まりません**。AWS Budgets のアラートは **知らせるだけ** です。止めるには、知らせを受けた人がリソースを削除する必要があります（Budgets の「アクション」で、IAM ポリシーを付けるなどの自動の対応を設定することもできます）。だからこそ、毎回の **後片付け** が大切です。

</details>

## 📝 SAA 試験のポイント

- **ルートユーザー** は日常の作業に使わない。**MFA** を設定し、アクセスキーは作らない。
- 複数の人・複数のアカウントのサインインをまとめて管理するなら **IAM Identity Center**（一時的な認証情報）。長期のアクセスキーはなるべく使わない。
- 権限は **最小権限の原則** で与える。人ではなく **グループ・許可セット** に付けると管理しやすい。
- **AWS Budgets** は予算を超えそうなときに **通知** する（自動では止まらない）。費用の分析は **Cost Explorer**。

[← 01 全体像](01-overview.md) ｜ [目次](../README.md) ｜ [次へ：03 S3 の基本と静的ウェブサイトホスティング →](03-s3-website.md)
