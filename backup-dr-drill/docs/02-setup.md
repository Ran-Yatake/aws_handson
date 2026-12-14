# 02 事前準備

[← 01 全体像](01-overview.md) ｜ [目次](../README.md) ｜ [次へ：03 インフラ構築 →](03-deploy-infra.md)

## この章のゴール

- AWS CLI から **自分専用の学習用のアカウント** を操作できる
- 使いすぎを防ぐ **予算アラート** が設定されている
- `tools/` 用の **Python の仮想環境（venv）** ができている
- **preflight.py** で、大阪リージョン・AWS Backup の DynamoDB の設定を確かめた
- CDK の **ブートストラップ**（東京と大阪の両方）が済んでいる

---

## 1. 必要なもの

| ツール | バージョンの目安 | 確認コマンド |
|---|---|---|
| AWS アカウント | **自分専用の学習用アカウント**（講師の指示に従う） | ― |
| AWS CLI | v2（新しいもの） | `aws --version` |
| Node.js | 22 以上（LTS 推奨） | `node --version` |
| Python | 3.11 以上 | `python --version`（Mac は `python3 --version`） |
| ブラウザ | Chrome・Edge など | ― |
| エディタ | VS Code など | ― |

> [!NOTE]
> **Docker は不要です**。Lambda のコードは、CDK が `lambda/api`・`lambda/dns_probe` のフォルダをそのまま zip にしてアップロードします。

> [!CAUTION]
> **会社や学校の共用のアカウント・本番の環境では、絶対に実習しないでください**。この教材は、わざとデータを消したり、API を止めたりします。対象は教材のリソースだけに絞っていますが、ほかの人の作業とぶつかると、だれのデータが消えたのか分からなくなります。

## 2. 教材フォルダを用意する

講師から配布されたフォルダ（`backup-dr-drill`）を作業用の場所に置き、ターミナルで開きます。

```bash
cd backup-dr-drill
```

以降、コマンドは **このフォルダを起点に** 説明します。

## 3. AWS の認証情報を設定する

講師の指示に従って、AWS CLI に認証情報を設定してください。

- **IAM Identity Center (SSO) を使う場合**：`aws configure sso`
- **コンソールのサインイン情報を使う場合**：`aws login`
- **アクセスキーを使う場合**：`aws configure`

> [!CAUTION]
> アクセスキーは **パスワードと同じ** です。チャットや GitHub に貼り付けないでください。

設定できたら、次のコマンドで確認します。

```bash
aws sts get-caller-identity
```

`Account`（12 桁のアカウント ID）と `Arn` が表示されれば OK です。**表示されたアカウントが、自分の学習用のアカウントであること** を必ず確かめてください。

この教材は、**東京（ap-northeast-1）** をふだんの場所（プライマリ）、**大阪（ap-northeast-3）** を DR の場所として使います。既定のリージョンは東京にしておきます（大阪を使うところは、スクリプトと CDK がリージョンを指定します）。

```bash
aws configure set region ap-northeast-1
```

> [!NOTE]
> SSO やプロファイルを使っている場合は、`AWS_PROFILE` を設定してください。`tools/` のスクリプトも `AWS_PROFILE` を読みます。

## 4. 予算アラートを設定する（必須）

バックアップ（リカバリーポイント）や Route 53 のヘルスチェックは、**残しておくだけで少しずつ費用がかかります**。消し忘れに気づけるように、最初に **AWS Budgets** で予算アラートを作っておきましょう。

1. AWS マネジメントコンソールで **Billing and Cost Management** → **予算（Budgets）** を開きます。
2. **予算を作成** → **テンプレートを使用** → **月次コスト予算** を選びます。
3. 予算額を **5 USD** など小さめにし、通知先に自分のメールアドレスを入れて作成します。

## 5. Python の仮想環境を用意する

```bash
cd tools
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

プロンプトの先頭に `(.venv)` と表示されたら、パッケージをインストールします。

```bash
pip install -r requirements.txt
```

| スクリプト | 何に使うか | 章 |
|---|---|---|
| `preflight.py` | 大阪リージョン・AWS Backup の設定・ブートストラップを調べる（読むだけ） | 02 |
| `seed.py` | 架空の予約データとサイトを入れ、ベースライン（正しい状態の記録）を取る | 03 |
| `site.py` | サイトを開く URL（1 時間だけ使える署名付き URL）を作る | 03・06・07 |
| `backup_now.py` | 今すぐバックアップ・大阪へのコピー・リカバリーポイントの一覧 | 04・06 |
| `break.py` | 誤削除・データ破損を起こす（教材のリソースだけ） | 05 |
| `restore.py` | 別名のテーブルに戻す・大阪に戻す・書き戻す・S3 を戻す | 05・06・07 |
| `verify.py` | 件数・チェックサムで、ベースラインと比べる | 05〜07 |
| `failover.py` | 東京の擬似障害・切り替えの様子 | 07 |
| `rto_timer.py` | 訓練の時間を計り、RTO・RPO を記録する | 07 |
| `cleanup.py` | リカバリーポイント・リストアしたテーブルを片付ける | 08 |

> [!TIP]
> PowerShell で「スクリプトの実行が無効」と表示される場合は、`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` を実行してから、もう一度有効化してください。

> [!NOTE]
> スクリプトは、訓練の記録（ベースライン・事故の時刻・リストアの記録・RTO の記録）を `tools/.drill/` フォルダに JSON で保存します。**消さないでください**（08 章のあとなら消してかまいません）。

## 6. preflight.py で確かめる（読むだけ）

`tools` フォルダで、次を実行します（**何も変更しません**。調べるだけです）。

```bash
python preflight.py
```

初めて使うアカウントなら、次のように表示されます（下 4 桁などは人によって違います）。

```text
■ アカウント: ********1234（下 4 桁）
  リージョン: 東京 ap-northeast-1 / 大阪 ap-northeast-3
■ 大阪リージョン
  OK    ap-northeast-3 を使えます（opt-in-not-required）
■ AWS Backup の DynamoDB の設定
  OK    ap-northeast-1: DynamoDB を対象にする=有効、高度な機能=有効
  OK    ap-northeast-3: DynamoDB を対象にする=有効、高度な機能=有効
■ CDK のブートストラップ
  注意  ap-northeast-1: まだです → 02 章の「npx cdk bootstrap」を実行してください
  注意  ap-northeast-3: まだです → 02 章の「npx cdk bootstrap」を実行してください
■ 教材のスタック
  OK    BackupDrDrillPrimaryStack（ap-northeast-1）: まだありません
  OK    BackupDrDrillDrStack（ap-northeast-3）: まだありません
  OK    BackupDrDrillDnsStack（ap-northeast-3）: まだありません

準備 OK です。03 章に進みましょう。
```

### 「高度な機能」が無効と表示されたら

DynamoDB のバックアップを **大阪へコピー** するには、AWS Backup の **DynamoDB の高度な機能**（advanced features）が有効である必要があります。2021 年 11 月より後に AWS Backup を使い始めたアカウントでは、最初から有効です（執筆時点の公式ドキュメント）。古いアカウントで `NG` と表示されたら、表示されたコマンドで有効にします（東京・大阪の両方）。

```bash
aws backup update-region-settings --region ap-northeast-1 \
  --resource-type-opt-in-preference DynamoDB=true \
  --resource-type-management-preference DynamoDB=true
aws backup update-region-settings --region ap-northeast-3 \
  --resource-type-opt-in-preference DynamoDB=true \
  --resource-type-management-preference DynamoDB=true
```

> [!IMPORTANT]
> 高度な機能を有効にすると、それ以降の DynamoDB のバックアップは **AWS Backup だけで削除できる** ようになります（DynamoDB のコンソールからは消せません）。また、**有効にする前に取ったバックアップはコピーできません**。会社のアカウントでは、ほかのチームのバックアップの運用に影響するので、勝手に変えずに管理者に相談します。

## 7. CDK の依存パッケージとブートストラップ

教材フォルダに戻り、`infra` フォルダで実行します。

```bash
cd ../infra
npm install
npx cdk --version
```

この教材は、**東京** と **大阪** の 2 つのリージョンにスタックを作ります。CDK は、リージョンごとに **ブートストラップ**（CDK がデプロイに使う S3 バケット・IAM ロールなどの準備）が必要です。次のコマンドは、`cdk.json` のアプリが使う **両方の環境** をまとめてブートストラップします。

```bash
npx cdk bootstrap
```

```text
 ✅  Environment aws://xxxxxxxxxxxx/ap-northeast-3 bootstrapped.
 ✅  Environment aws://xxxxxxxxxxxx/ap-northeast-1 bootstrapped.
```

すでに実行済みの場合は「no changes」と表示されますが、問題ありません。もう一度 `python preflight.py`（`tools` フォルダで）を実行して、ブートストラップが両方とも `OK` になったことを確かめましょう。

> [!TIP]
> 片方のリージョンだけ失敗した場合は、`npx cdk bootstrap aws://<アカウントID>/ap-northeast-3` のように、環境を指定して実行できます。

---

## ✅ チェックリスト

- [ ] `aws sts get-caller-identity` で **自分の学習用のアカウント** が表示された
- [ ] 予算アラートを設定した
- [ ] `tools/.venv` を作り、`pip install` が成功した
- [ ] `python preflight.py` で、大阪リージョンと AWS Backup の DynamoDB の設定が `OK` になった
- [ ] `npx cdk bootstrap` が東京と大阪の両方で成功した

## 💡 考えてみよう

- DR の場所として、東京からなるべく **遠い** リージョン（例：海外）を選ぶ利点と欠点は何でしょうか。この教材が大阪を選んだ理由を考えてみましょう。
- 「DR 用のリージョンでも、ふだんからブートストラップや設定の確認をしておく」ことは、なぜ大切なのでしょうか。

<details>
<summary>解答例</summary>

- **遠い利点**：大きな地震などの **同じ災害** に巻き込まれにくくなります。**欠点**：データの転送に時間がかかる（レプリケーションの遅れが大きい）、**データを国外に置けない** という決まり（法律・契約・社内規程）に触れることがある、使えるサービスや料金が違う、などです。大阪は国内なので、データの保管場所の決まりを守りやすく、東京から十分に離れています。ただし、**大阪では使えない・機能が少ないサービス** もあるため、DR に使うサービスが大阪にあるかを事前に確かめる必要があります（この教材のサービスはすべて大阪で使えます）。
- 障害が起きてから「大阪はブートストラップしていなかった」「大阪では AWS Backup の設定が無効だった」と気づくと、そこで RTO が大きく延びます。**DR 側の準備は、ふだんのうちに、何もない平常時に確かめておく** ものです。さらに、東京の障害のときは、**東京にある管理の道具**（コンソールの一部・CI/CD など）も使いにくいかもしれません。

</details>

[← 01 全体像](01-overview.md) ｜ [目次](../README.md) ｜ [次へ：03 インフラ構築 →](03-deploy-infra.md)
