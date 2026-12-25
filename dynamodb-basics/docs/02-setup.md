# 02 事前準備

[← 01 全体像](01-overview.md) ｜ [目次](../README.md) ｜ [次へ：03 テーブルを作って項目を操作しよう →](03-table-and-keys.md)

## この章のゴール

- **ルートユーザー** に **MFA** を設定し、ふだんの作業には使わないことにした
- 作業用のユーザー（**IAM Identity Center** のユーザー、または **IAM ユーザー**）でサインインできる
- 使いすぎを防ぐ **予算アラート** が設定されている
- **AWS CLI** と、`tools/` 用の **Python の仮想環境** が使える

---

> [!NOTE]
> すでに姉妹教材（入門編）で 1〜4 を済ませている人は、**5 と 6 だけ** 行えば OK です。くわしい画面の手順は、入門編「[はじめての EC2 で Web サイトを公開しよう](../../ec2-web-hosting/docs/02-setup.md)」の 02 章にもあります。

## 1. 必要なもの

| もの | 説明 |
|---|---|
| AWS アカウント | **自分専用の学習用アカウント**（講師の指示に従う） |
| ブラウザ | Chrome・Edge・Firefox・Safari の新しいもの |
| スマートフォン | MFA のアプリを入れる。パスキーやセキュリティキーでも可 |
| AWS CLI v2 | 確認用のコマンドと、スクリプトの認証に使う。**AWS CloudShell** でも代用できる |
| Python 3.11 以上 | `tools/` のスクリプトに使う（03〜08 章） |
| （07 章で必要）Node.js 22 以上 | CDK に使う |

> [!NOTE]
> **コンソールの画面は、ときどき変わります**。この教材のボタン名・メニュー名は **執筆時点の日本語の表示**（括弧の中は英語の表示）を目安にしています。少し違っていても、近い名前のものを探してください。言語は、右上の歯車（**設定**）→ **言語** で切り替えられます。

## 2. ルートユーザーを守る（MFA）

アカウントを作ったときのメールアドレスでサインインする **ルートユーザー** は、**何でもできる** ので、盗まれると取り返しがつきません。

1. ルートユーザーでサインインし、右上のアカウント名 → **セキュリティ認証情報**（Security credentials）を開きます。
2. **多要素認証 (MFA)** の **MFA デバイスの割り当て**（Assign MFA device）を押し、画面の指示に従って登録します。
3. ルートユーザーの **アクセスキーは作りません**（あれば削除します）。

> [!CAUTION]
> ここから先の作業は、**ルートユーザーではなく、次の 3 で用意する作業用のユーザー** で行います。

## 3. 作業用のユーザーを用意する

講師の指示に従って、次のどちらかを用意してください。

- **A. IAM Identity Center のユーザー（おすすめ）**：ユーザーを追加 → **許可セット** で **AdministratorAccess** を作成 → 自分のアカウントに割り当て → 招待メールからパスワードと MFA を設定し、**AWS アクセスポータル** からサインインします。
- **B. IAM ユーザー**：**IAM** → **ユーザー** → **ユーザーの作成** で、コンソールへのアクセスを付けて作り、**AdministratorAccess** をアタッチします。サインインし直して、MFA を設定します。

> [!WARNING]
> **AdministratorAccess** は「ほぼ何でもできる」権限で、**学習用の簡略化** です。本番では、必要な操作だけを、必要なテーブルだけに許可します（**最小権限**）。くわしくは、入門編「[IAM で安全な権限設計を学ぼう](../../iam-basics/README.md)」で扱います。

## 4. 予算アラートを設定する（必須）

1. コンソールの検索欄で `Billing` と入力し、**Billing and Cost Management** を開きます。
2. 左のメニューの **予算**（Budgets）→ **予算を作成**（Create budget）を押します。
3. **テンプレートを使用 (シンプル)** → **月次コスト予算**（Monthly cost budget）を選びます。
4. 予算名（例：`study-monthly`）、予算額に **5**（USD）などの小さな金額、**E メールの受信者** に自分のメールアドレスを入れて、**予算を作成** を押します。

> [!NOTE]
> 執筆時点では、2025 年 7 月 15 日以降に作ったアカウントは **無料プラン／有料プラン** とクレジット、それより前のアカウントは 12 か月の無料利用枠です。DynamoDB には、期限のない無料枠（25 GB の保存と、**プロビジョンド** の 25 RCU・25 WCU など）もあります。**オンデマンドの読み書きは、この 25 RCU・25 WCU の対象外** です。変わることがあるので、[AWS 無料利用枠](https://aws.amazon.com/free/) で確認してください。

## 5. リージョンを東京にする

コンソールの右上のリージョンの表示を押し、**アジアパシフィック (東京) ap-northeast-1** を選びます。DynamoDB のテーブルは **リージョンごと** に作られます。「作ったテーブルが見当たらない」ときは、まずリージョンを確かめましょう。

## 6. AWS CLI と Python の仮想環境を用意する

### AWS CLI

[AWS CLI のインストール](https://docs.aws.amazon.com/ja_jp/cli/latest/userguide/getting-started-install.html) の手順で **AWS CLI v2** を入れ、認証情報を設定します。

- **IAM Identity Center を使う場合**：`aws configure sso`
- **コンソールのサインイン情報を使う場合**：`aws login`

次のコマンドで確認します（PowerShell・bash 共通）。

```bash
aws sts get-caller-identity
aws configure set region ap-northeast-1
```

`Arn` が `...:root` で終わっていたら、ルートユーザーの認証情報です。作業用のユーザーに切り替えてください。

> [!IMPORTANT]
> この教材は、**アクセスキー（長期の認証情報）を作らずに進められます**。どちらの方法も、期限つきの一時的な認証情報を使います。期限が切れたら、もう一度サインインしてください。

### Python の仮想環境

```bash
cd dynamodb-basics/tools
python -m venv .venv
```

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
python load_orders.py --dry-run
```

`--dry-run` は AWS につながず、これから入れるデータだけを表示します。

```text
注文 3,000 件・商品 10 件
  注文 1 件の大きさ: 平均 474 バイト（403〜552）、合計 1,388 KB
  状態: {'SHIPPED': 2831, 'CANCELLED': 68, 'PENDING': 101}
  C-001 さんの注文: 65 件
```

| スクリプト | 何に使うか | 章 |
|---|---|---|
| `load_orders.py` | 架空の注文 3,000 件と商品 10 件を入れる | 03・07 |
| `compare_query_scan.py` | 読み方ごとの消費キャパシティーを比べる（読むだけ） | 04・07 |
| `consistency_test.py` | 結果整合性と強い整合性を比べる | 04 |
| `place_order.py` | 在庫を減らして注文を書く（トランザクション） | 05・06 |
| `capacity_calc.py` | RCU / WCU の計算の答え合わせ（AWS につながない） | 05 |
| `throttle_test.py` | 実験用テーブルでスロットリングを起こす | 05 |
| `holds.py` | 期限つきの「取り置き」を作る・見る | 06 |
| `leftovers.py` | 消し残りを調べる（読むだけ） | 08 |

> [!TIP]
> - PowerShell で「スクリプトの実行が無効」と表示される場合は、`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` を実行してから、もう一度有効化してください。
> - PC に入れられない場合は、コンソールの上のバーの **CloudShell** が使えます。`tools/` のファイルをアップロードし、`pip install --user boto3` をしてから実行します。

---

## ✅ チェックリスト

- [ ] ルートユーザーと作業用のユーザーに MFA を設定した
- [ ] 予算アラート（月 5 USD など）を作った
- [ ] コンソールのリージョンが **東京** になっている
- [ ] `aws sts get-caller-identity` が動いた
- [ ] `python load_orders.py --dry-run` で「C-001 さんの注文: 65 件」と表示された

## 💡 考えてみよう

- `load_orders.py` を動かすのに必要な権限は、AdministratorAccess でなければいけないでしょうか。最小にすると、どんな操作とリソースになるでしょうか。
- EC2 や Lambda から DynamoDB を使うとき、データベースのユーザー名とパスワードはどこに書くのでしょうか。

<details>
<summary>解答例</summary>

- 必要なのは `dynamodb:BatchWriteItem` だけで、対象は `kotori-orders` と `kotori-products` の 2 つのテーブルの ARN です。最小権限なら、この組み合わせだけを許可します。
- DynamoDB には、データベースのパスワードがありません。**IAM の権限** で守ります。EC2 ならインスタンスプロファイル、Lambda なら実行ロールの **IAM ロール** に、必要な操作だけを許可します。アクセスキーをコードに書いてはいけません。

</details>

## 📝 SAA 試験のポイント

- **ルートユーザー** は日常の作業に使わない。**MFA を設定** し、**アクセスキーは作らない**。
- DynamoDB へのアクセスは **IAM** で制御する。アプリには **IAM ロール** で権限を渡す。
- IAM ポリシーの条件キー `dynamodb:LeadingKeys` を使うと、「**自分のパーティションキーの項目だけ**」に絞れる（項目レベルの制御）。
- VPC の中からインターネットを通らずに DynamoDB を使うには、**ゲートウェイ型の VPC エンドポイント**（追加料金なし）。S3 と DynamoDB が対象。
- **AWS Budgets** は、予算を超えそうなときに通知する。自動では止まらない（予算アクションで制御もできる）。

[← 01 全体像](01-overview.md) ｜ [目次](../README.md) ｜ [次へ：03 テーブルを作って項目を操作しよう →](03-table-and-keys.md)
