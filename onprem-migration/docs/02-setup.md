# 02 事前準備

[← 01 全体像](01-overview.md) ｜ [目次](../README.md) ｜ [03 移行元と棚卸し →](03-inventory.md)

## この章のゴール

- 必要なツールが入っていて、一時的な認証情報で AWS を使える
- 予算アラートがある
- 道具とアプリのテストを、自分のパソコンで動かせる
- CDK のコードが、テンプレートに変換できる

---

## 1. 必要なもの

| ツール | バージョンの目安 | 確認コマンド |
|---|---|---|
| AWS アカウント | 学習用。講師の指示に従う | ― |
| AWS CLI | v2（`aws login` を使うなら 2.32.0 以上） | `aws --version` |
| Session Manager プラグイン | 新しいもの | `session-manager-plugin` |
| Node.js | 22 以上 | `node --version` |
| Python | 3.11 以上 | `python --version`（Mac は `python3 --version`） |

**Session Manager プラグイン** は、AWS CLI からサーバーに入るための追加の部品です。AWS の公式ドキュメント「Install the Session Manager plugin for the AWS CLI」の手順で入れます。入れたあとは、ターミナルを開き直してください。

> [!TIP]
> Mac では、`python` の代わりに `python3` と打ってください。

### なぜ SSH を使わないのか

サーバーに入る方法として SSH がよく知られています。SSH には、22 番の入口と、鍵のファイルが必要です。Session Manager なら、**入口を開けず、鍵も持たず** に入れます。だれが使えるかは IAM で決まり、開始と終了は CloudTrail に残ります。

## 2. AWS の認証情報を設定する

- **IAM Identity Center を使う場合**：`aws configure sso` で設定し、`aws sso login` でサインイン
- **コンソールのサインイン情報を使う場合**：`aws login`

どちらも、しばらくすると切れる **一時的な認証情報** です。**アクセスキーは作りません**。

名前付きのプロファイルを使うときは、このあとのコマンドの前に、環境変数で指定します。ターミナルを開き直したら、もう一度行います。

**Windows（PowerShell）**

```powershell
$env:AWS_PROFILE = "自分のプロファイル名"
```

**Mac / Linux**

```bash
export AWS_PROFILE=自分のプロファイル名
```

確かめます。

```bash
aws sts get-caller-identity
aws configure get region
```

1 つ目は、12 桁のアカウント ID が出れば成功です。2 つ目は `ap-northeast-1`（東京）と出ることを確かめます。違うときは、次のように直します。

```bash
aws configure set region ap-northeast-1
```

> [!IMPORTANT]
> この教材では、IAM のロールも作ります。自分のユーザーには、管理者に近い権限が必要です。仕事で使っているアカウントではなく、学習用のアカウントで行ってください。

## 3. 予算アラートを設定する（強く推奨）

この教材には、**時間ごとに料金がかかるもの** が多くあります。消し忘れに気付けるよう、先に **AWS Budgets** を設定します。

1. AWS のコンソールで **Billing and Cost Management** → **予算** を開きます。
2. **予算を作成** → **テンプレートを使用** → **月次コスト予算** を選びます。
3. 金額を **5 USD** など小さめにし、通知先に自分のメールアドレスを入れて作ります。

> [!WARNING]
> 予算アラートは **知らせるだけ** で、料金を止めてはくれません。知らせが届くまでに、時間もかかります。

## 4. Python の道具を用意する

教材フォルダ（`onprem-migration`）で、**仮想環境**（この教材だけの Python の置き場所）を作ります。

```bash
python -m venv tools/.venv
```

有効にします。ターミナルを新しく開いたときは、毎回行います。

**Windows（PowerShell）**

```powershell
.\tools\.venv\Scripts\Activate.ps1
```

**Mac / Linux**

```bash
source tools/.venv/bin/activate
```

先頭に `(.venv)` と出たら、パッケージを入れます。

```bash
pip install -r tools/requirements.txt
```

`requirements.txt` には `boto3[crt]` と書いてあります。`[crt]` は追加の部品です。これがないと、`aws login` の認証情報を Python から読むときに `MissingDependencyException` で止まります。

道具は次の 5 つです。

| ファイル | 役割 |
|---|---|
| `connect.py` | サーバーに入る。注文台帳をブラウザで開く |
| `dms.py` | DMS の証明書の用意、接続テスト、開始、状態の確認、外部キーの設定の切り替え |
| `pause.py` | 途中で休むときに、サーバーとデータベースを止める |
| `leftovers.py` | 消し忘れを調べる（読むだけ） |
| `common.py` | 上の 4 つが使う共通の部品 |

### 道具のテスト

`moto` は、AWS のまねをする部品です。本物の AWS にはつなぎません。

```bash
pip install moto
python -B -m unittest discover -s tools/tests
```

最後に `OK` と出れば成功です。

## 5. 注文台帳を、手元でテストする

アプリも、AWS にデプロイする前に手元で確かめられます。データベースの代わりに **SQLite**（ファイル 1 つで動く小さなデータベース）を使います。

```bash
pip install flask pymysql
python -B -m unittest discover -s app/tests -t app
```

`OK` と出れば成功です。テストの 1 つは、`readonly`（読み取り専用）のときに **すべての書き込みが断られる** ことを確かめています。切り替えの日に使う、大事なスイッチです。

> [!NOTE]
> SQLite と MariaDB は、同じではありません。このテストで確かめられるのは、アプリの動きだけです。MariaDB での動きは、サーバーの上で確かめる必要があります。

## 6. CDK の準備

```bash
cd infra
npm install
npx cdk synth -q
```

`cdk synth` は、コードを CloudFormation のテンプレートに変換します。AWS には何も作りません。「CA の証明書がまだないので、DMS のスタックは出てきません」と出ますが、これは正しい動きです。

スタックは、役割と **消すタイミング** で分けてあります。

| スタック | 中身 | 消すとき |
|---|---|---|
| `OnpremMigrationNetwork` | 2 つの VPC、線、社内の DNS、社内 PC | 最後 |
| `OnpremMigrationOldServer` | 古いサーバー | 引っ越しが終わり、戻さないと決めたとき |
| `OnpremMigrationDns` | `orders` という名前の行き先 | 最後の片付け |
| `OnpremMigrationAws` | RDS、S3、新しいサーバー | 最後の片付け |
| `OnpremMigrationDms` | DMS | 切り替えが終わったら、すぐ |

はじめて CDK を使うアカウントでは、デプロイの前に **ブートストラップ**（CDK が使う S3 バケットなどの用意）を 1 回だけ行います。ほかの教材で、もう行った人は飛ばしてかまいません。時間ごとの料金はかかりません。`123456789012` は、自分のアカウント ID に変えてください。

```bash
npx cdk bootstrap aws://123456789012/ap-northeast-1
cd ..
```

> [!CAUTION]
> 古いサーバーは、CDK から見ると「作り直せるもの」です。設定を変えてデプロイし直すと、**サーバーが新しく置きかわり、中のデータが消える** ことがあります。一度作ったら、`OnpremMigrationOldServer` はデプロイし直さないでください。ほかのスタックをデプロイするときは、`--exclusively`（短く書くと `-e`）を付けて、そのスタックだけを対象にします。

---

## ✅ チェックリスト

- [ ] `aws sts get-caller-identity` が成功した
- [ ] `session-manager-plugin` が見つかる
- [ ] 予算アラートを作った
- [ ] 道具のテストとアプリのテストが `OK` になった
- [ ] `npx cdk synth -q` が成功した
- [ ] ブートストラップが終わった
- [ ] 03 章から 10 章までを続けて行う日を決めた

> [!IMPORTANT]
> 次の 03 章から、時間ごとの料金がかかり始めます。[README の時間割](../README.md#1-日で終える時間割) を見て、**03 章から 10 章までを続けて行える日** に始めてください。

## 💡 考えてみよう

**Q1.** スタックを 1 つにまとめず、5 つに分けたのはなぜですか。

<details>
<summary>解答例</summary>

消すタイミングが違うからです。DMS は切り替えのあとすぐに消したいですが、RDS は残します。古いサーバーは、戻す可能性がある間は残します。分けておけば、ほかに影響を出さずに、1 つずつ消せます。
</details>

[← 01 全体像](01-overview.md) ｜ [目次](../README.md) ｜ [03 移行元と棚卸し →](03-inventory.md)
