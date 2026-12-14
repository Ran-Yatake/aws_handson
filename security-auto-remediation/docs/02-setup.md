# 02 事前準備

[← 01 全体像](01-overview.md) ｜ [目次](../README.md) ｜ [次へ：03 インフラ構築 →](03-deploy-infra.md)

## この章のゴール

- AWS CLI から **自分専用の学習用のアカウント** を操作できる
- 使いすぎを防ぐ **予算アラート** が設定されている
- `tools/` 用の **Python の仮想環境（venv）** ができている
- **preflight.py** で、GuardDuty・Config・Security Hub が **すでに有効かどうか** を調べ、CDK の設定を決めた
- CDK の **ブートストラップ**（東京と us-east-1）が済んでいる

---

## 1. 必要なもの

| ツール | バージョンの目安 | 確認コマンド |
|---|---|---|
| AWS アカウント | **自分専用の学習用アカウント**（講師の指示に従う） | ― |
| AWS CLI | v2（新しいもの） | `aws --version` |
| Node.js | 22 以上（LTS 推奨） | `node --version` |
| Python | 3.11 以上 | `python --version`（Mac は `python3 --version`） |
| メールアドレス | 通知を受け取れる **自分の** アドレス | ― |
| エディタ | VS Code など | ― |

> [!NOTE]
> **Docker は不要です**。Lambda のコードは、CDK が `lambda/` フォルダをそのまま zip にしてアップロードします。

> [!CAUTION]
> **会社や学校の共用のアカウント・AWS Organizations の組織の配下のアカウント・本番の環境では、絶対に実習しないでください**。GuardDuty・Config・Security Hub は **アカウント全体の設定** です。組織で一括管理されているアカウントで有効化・無効化をすると、**組織の設定とぶつかったり、ほかの人の監視を止めたり** します。

## 2. 教材フォルダを用意する

講師から配布されたフォルダ（`security-auto-remediation`）を作業用の場所に置き、ターミナルで開きます。

```bash
cd security-auto-remediation
```

以降、コマンドは **このフォルダを起点に** 説明します。

## 3. AWS の認証情報を設定する

講師の指示に従って、AWS CLI に認証情報を設定してください。

- **IAM Identity Center (SSO) を使う場合**：`aws configure sso`
- **コンソールのサインイン情報を使う場合**：`aws login`
- **アクセスキーを使う場合**：`aws configure`

> [!CAUTION]
> アクセスキーは **パスワードと同じ** です。チャットや GitHub に貼り付けないでください。この教材の 06 章でも「アクセスキーが作られた」ことを検知する練習をします。

設定できたら、次のコマンドで確認します。

```bash
aws sts get-caller-identity
```

`Account`（12 桁のアカウント ID）と `Arn` が表示されれば OK です。**表示されたアカウントが、自分の学習用のアカウントであること** を必ず確かめてください。

この教材は **東京リージョン（ap-northeast-1）** で動かします（IAM のイベントの転送だけ us-east-1 を使います）。

```bash
aws configure set region ap-northeast-1
```

> [!NOTE]
> SSO やプロファイルを使っている場合は、`AWS_PROFILE` を設定してください。`tools/` のスクリプトも `AWS_PROFILE` を読みます。

## 4. 予算アラートを設定する（必須）

GuardDuty・Config・Security Hub は、**有効にしている間ずっと** 少しずつ費用がかかります。消し忘れに気づけるように、最初に **AWS Budgets** で予算アラートを作っておきましょう。

1. AWS マネジメントコンソールで **Billing and Cost Management** → **予算（Budgets）** を開きます。
2. **予算を作成** → **テンプレートを使用** → **月次コスト予算** を選びます。
3. 予算額を **5 USD** など小さめにし、通知先に自分のメールアドレスを入れて作成します。

> [!TIP]
> この教材の内容と関係が深いので、ついでに **ルートユーザーに MFA が設定されているか** も確かめておきましょう（コンソール右上のアカウント名 → **セキュリティ認証情報**）。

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
| `preflight.py` | GuardDuty・Config・Security Hub がすでに有効か、組織の配下かを調べ、CDK の設定の推奨値を出す（読むだけ） | 02 |
| `break.py` | わざと設定ミスを作る（教材のリソースだけ） | 04・05・06 |
| `status.py` | Config のルールの結果・練習用のリソース・GuardDuty・承認フローの様子を表で見る | 04〜07 |
| `audit.py` | 監査ログ（DynamoDB）を新しい順に見る | 04〜07 |
| `sample_findings.py` | GuardDuty のサンプル・模擬の検出結果を作る | 06・07 |
| `dummy_ec2.py` | ダミー EC2 を止める・動かす | 03・07 |
| `cleanup.py` | 練習の残り（鍵・SG・隔離）を片付ける | 08 |

> [!TIP]
> PowerShell で「スクリプトの実行が無効」と表示される場合は、`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` を実行してから、もう一度有効化してください。

## 6. preflight.py で「すでに有効か」を調べる（重要）

![preflight.py の考え方](../images/preflight.svg)

GuardDuty・Config のレコーダー・Security Hub は、**1 つのアカウントの 1 つのリージョンに 1 つ** しか作れません。前の授業や自分の勉強で **すでに有効にしている** のに、CDK でもう一度有効にしようとすると、**デプロイが失敗** します。

`tools` フォルダで、次を実行します（**何も変更しません**。調べるだけです）。

```bash
python preflight.py
```

初めて使うアカウントなら、次のように表示されます（下 4 桁などは人によって違います）。

```text
■ アカウント: ********1234（下 4 桁）  ARN の種類: user
  リージョン: ap-northeast-1
■ AWS Organizations
  OK    組織には入っていません（自分専用のアカウント）
■ Amazon GuardDuty
  OK    まだ有効ではありません → この教材で有効にします（30 日間の無料トライアルの対象になることがあります）
■ AWS Config
  OK    レコーダーはまだありません → この教材で作ります（記録するのは 3 種類のリソースだけ）
■ AWS Security Hub
  OK    Security Hub CSPM はまだ有効ではありません → この教材で有効にします（標準は自動で有効にしません）
■ CDK のブートストラップ
  注意  ap-northeast-1 はまだです → 02 章の「npx cdk bootstrap」を実行してください
  注意  us-east-1 はまだです → 02 章の「npx cdk bootstrap」を実行してください

================================================================
推奨の設定（infra/cdk.json の context をこの値にしてください）
================================================================
  "enableGuardDuty": true,
  "enableConfigRecorder": true,
  "enableSecurityHub": true,
```

すでに GuardDuty を使っているアカウントなら、たとえば次のように表示されます。

```text
■ Amazon GuardDuty
  注意  すでにディテクターがあります（状態: ENABLED）
        → CDK では有効にしません（enableGuardDuty=false）。今のディテクターをそのまま使います
```

表示された推奨値を、`infra/cdk.json` の `context` に書き写します。

```json
"enableGuardDuty": true,
"enableConfigRecorder": true,
"enableSecurityHub": true,
```

> [!IMPORTANT]
> **なぜ「重ねて有効にする」と困るのか**
>
> - **失敗する**：GuardDuty のディテクター・Config のレコーダー・Security Hub は 1 つしか作れないので、2 つ目を作ろうとした CloudFormation がエラーで止まります（スタックはロールバックされます）。
> - **組織とぶつかる**：Organizations で **委任管理者** が一括で有効にしているアカウントでは、メンバーのアカウント側で有効・無効を切り替えられないか、組織の設定と食い違います。
> - **後片付けで消してしまう**：もし「前から使っていたもの」を CDK で作り直せたとしても、`cdk destroy` のときに **一緒に消えて**、もともとの監視まで止まります。
>
> だから、**すでに有効なものは false**（CDK では触らない）にして、今あるものをそのまま使います。false にしたサービスは、`cdk destroy` でも止まりません（08 章）。

> [!WARNING]
> **一度 true でデプロイしたあとに false に変えて再デプロイすると、CDK はそのサービスを削除（無効化）します**。preflight.py は、教材のスタックがすでにある場合はその出力を読み、「教材が作ったもの」は true のままにするよう勧めます。迷ったら、変更する前に講師に相談してください。

もし **Config のレコーダーがすでにあり、教材で使う種類（SG・S3 バケット・IAM ユーザー）を記録していない** と表示されたら、04・05 章の一部が動きません。講師に相談してください。

## 7. 通知のメールアドレスを設定する

`infra/cdk.json` の `notifyEmail` に、**自分のメールアドレス** を入れます（例は例示用のアドレスです）。

```json
"notifyEmail": "you@example.com",
```

> [!NOTE]
> `npx cdk deploy --all -c notifyEmail=you@example.com` のようにコマンドで渡すこともできますが、**毎回渡さないと購読が消えてしまう** ので、`cdk.json` に書くほうが安全です。
> 03 章のデプロイのあと、**AWS Notification - Subscription Confirmation** という件名のメールが届くので、本文の **Confirm subscription** を押して購読を確定します。

## 8. CDK の依存パッケージとブートストラップ

教材フォルダに戻り、`infra` フォルダで実行します。

```bash
cd ../infra
npm install
npx cdk --version
```

この教材は、**東京（本体）** と **us-east-1（IAM のイベントの転送）** の 2 つのリージョンにスタックを作ります。次のコマンドは、`cdk.json` のアプリが使う **両方の環境** をまとめてブートストラップします。

```bash
npx cdk bootstrap
```

```text
 ✅  Environment aws://xxxxxxxxxxxx/ap-northeast-1 bootstrapped.
 ✅  Environment aws://xxxxxxxxxxxx/us-east-1 bootstrapped.
```

すでに実行済みの場合は「no changes」と表示されますが、問題ありません。

> [!TIP]
> us-east-1 を使いたくない場合は、`cdk.json` の `forwardGlobalEvents` を `false` にします。その場合、06 章の「アクセスキーの作成」「ルートのサインイン」の本物のイベントは東京に届きません（模擬のイベントでは練習できます）。

---

## ✅ チェックリスト

- [ ] `aws sts get-caller-identity` で **自分の学習用のアカウント** が表示された
- [ ] 予算アラートを設定した
- [ ] `tools/.venv` を作り、`pip install` が成功した
- [ ] `python preflight.py` を実行し、Organizations の配下でないことを確かめた
- [ ] preflight の推奨値を `cdk.json` の `enableGuardDuty` / `enableConfigRecorder` / `enableSecurityHub` に書いた
- [ ] `notifyEmail` に自分のメールアドレスを書いた
- [ ] `npx cdk bootstrap` が東京と us-east-1 の両方で成功した

## 💡 考えてみよう

- 会社のアカウントでは、GuardDuty を各アカウントの担当者がばらばらに有効にするのではなく、組織でまとめて有効にすることが多いです。なぜでしょうか。
- preflight.py は「何も変更しない」ように作られています。デプロイの前の確認のスクリプトが、勝手に設定を変えると何が困るでしょうか。

<details>
<summary>解答例</summary>

- **有効にし忘れるアカウントが出ない**（新しく作ったアカウントにも自動で有効になる）、**検出結果を 1 か所（委任管理者のアカウント）で見られる**、**メンバーのアカウントの人が勝手に無効にできない**（攻撃者が足あとを消すために GuardDuty を止める、ということも防げる）からです。09 章で、Organizations の **委任管理者** を紹介します。
- 確認のつもりで実行した人が、気づかないうちに **アカウントの状態を変えてしまい**、何が変わったのか分からなくなります。さらに、権限の強い人が実行すると、組織の設定まで壊すおそれがあります。**確認（読むだけ）と変更（CDK のデプロイ）を分け**、変更は記録の残る方法（IaC）でだけ行うのが安全です。

</details>

[← 01 全体像](01-overview.md) ｜ [目次](../README.md) ｜ [次へ：03 インフラ構築 →](03-deploy-infra.md)
